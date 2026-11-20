// Host-only BOINC wrapper. The card process owns no BOINC state.
#include "boinc_api.h"
#include "graphics2.h"
#include "knc_graphics_format.h"
#include <cstring>
#include <functional>
#include "filesys.h"
#include "util.h"
#include <sys/cygwin.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <iostream>
#include <map>
#include <memory>
#include <vector>
#include <chrono>
#include <stdexcept>
#include <cmath>
#include <cfloat>
#include <climits>
#include <algorithm>
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;
struct Unreachable: std::runtime_error { using std::runtime_error::runtime_error; };
struct SetupFault: std::runtime_error { using std::runtime_error::runtime_error; };
// The card presented a host key the project pin does not hold. Owner action is needed,
// so it is never retried in-process: a setup fault (one-hour temporary exit with a notice).
struct HostKeyMismatch: SetupFault { using SetupFault::SetupFault; };
struct AdmissionWait: std::runtime_error { using std::runtime_error::runtime_error; };
struct UnsafeCleanup: std::runtime_error { using std::runtime_error::runtime_error; };
static std::string trim(std::string s) {
    auto b=s.find_first_not_of(" \t\r\n"), e=s.find_last_not_of(" \t\r\n");
    return b==s.npos ? "" : s.substr(b,e-b+1);
}
static std::string quote(const std::string& s) {
    std::string r(1,39);
    for (char c:s) r += c==39 ? std::string({39,34,39,34,39}) : std::string(1,c);
    return r+char(39);
}
static fs::path posix(const std::string& s) {
    if (s.find(char(92))==s.npos && !(s.size()>1 && s[1]==':')) return s;
    ssize_t n=cygwin_conv_path(CCP_WIN_A_TO_POSIX,s.c_str(),nullptr,0);
    if (n<0) throw std::runtime_error("cannot convert path: "+s);
    std::vector<char> b(n);
    if (cygwin_conv_path(CCP_WIN_A_TO_POSIX,s.c_str(),b.data(),b.size())) throw std::runtime_error("path conversion failed");
    return b.data();
}
static std::string native(const fs::path& p) {
    auto s=fs::absolute(p).string();
    ssize_t n=cygwin_conv_path(CCP_POSIX_TO_WIN_A,s.c_str(),nullptr,0);
    if (n<0) throw std::runtime_error("native path conversion failed");
    std::vector<char> b(n);
    if (cygwin_conv_path(CCP_POSIX_TO_WIN_A,s.c_str(),b.data(),b.size())) throw std::runtime_error("native path conversion failed");
    return b.data();
}
static std::string read(const fs::path& p) { std::ifstream f(p); return {std::istreambuf_iterator<char>(f),{}}; }
static void write(const fs::path& p, const std::string& s) {
    std::ofstream f(p); f<<s; f.close();
    if (!f) throw fs::filesystem_error("write failed",p,std::make_error_code(std::errc::io_error));
}
static void replace_file(const fs::path& path,const std::string& data) {
    auto tmp=path; tmp+=".tmp";
    write(tmp,data);
    fs::rename(tmp,path);
}
static void log(const std::string& s) {
    std::cerr<<"knc_wrapper: "<<s<<std::endl;
    std::ofstream("knc_wrapper.log",std::ios::app)<<s<<'\n';
}
struct Config {
    std::string host,user,key,known_hosts,ssh="C:/Windows/System32/OpenSSH/ssh.exe",scp="C:/Windows/System32/OpenSSH/scp.exe";
    std::string base="/tmp/knc-boinc", app="milkyway_nbody.mic";
    fs::path package;
    fs::path ledger=posix("C:/Users/xuzhi/Documents/card-coordination/jobs.jsonl");
    fs::path latch=posix("C:/Users/xuzhi/Documents/gcc_knc/.work/_state/card-dma-active.lock");
    bool booking=true;
    double host_checkpoint_interval=60,checkpoint_interval=120,booking_suspend_timeout=300,ledger_fault_timeout=600;
    int threads=240,retries=3,app_restarts=3,connect=10,bodies=64;
    double poll=10,checkpoint_timeout=60,snapshot_interval=5;
    Config(const fs::path& file, const fs::path& exe) {
        package=exe/"card";
        std::ifstream f(file); if (!f) throw std::runtime_error("cannot read knc_wrapper.cfg");
        std::string line;
        unsigned line_number=0;
        while (std::getline(f,line)) {
            ++line_number;
            line=trim(line); if (line.empty() || line[0]=='#') continue;
            auto eq=line.find('='); if (eq==line.npos) throw std::runtime_error("expected key=value on line "+std::to_string(line_number));
            auto k=trim(line.substr(0,eq)), v=trim(line.substr(eq+1));
            if ((k=="booking_ledger" || k=="dma_stop_latch") && v.empty())
                throw std::runtime_error("missing path for "+k);
            auto number=[&](double minimum,double maximum,bool integer=false) {
                try {
                    size_t end=0;
                    double n=std::stod(v,&end);
                    if (end==v.size() && std::isfinite(n) && n>=minimum && n<=maximum &&
                        (!integer || n==std::floor(n))) return n;
                } catch (const std::logic_error&) {}
                throw std::runtime_error("invalid value for "+k);
            };
            if (k=="host") host=v; else if (k=="user") user=v; else if (k=="ssh_key") key=v;
            else if (k=="known_hosts") known_hosts=v;
            else if (k=="ssh_path") ssh=v; else if (k=="scp_path") scp=v;
            else if (k=="remote_base") base=v; else if (k=="app") app=v;
            else if (k=="package_dir") package=posix(v);
            else if (k=="OMP_NUM_THREADS") threads=number(1,INT_MAX,true);
            else if (k=="retry_limit") retries=number(0,100,true);
            else if (k=="app_restart_limit") app_restarts=number(0,100,true);
            else if (k=="connect_timeout") connect=number(1,600,true);
            else if (k=="poll_interval") poll=number(.05,3600);
            else if (k=="checkpoint_timeout") checkpoint_timeout=number(1,DBL_MAX);
            else if (k=="snapshot_interval") snapshot_interval=number(.05,3600);
            else if (k=="host_checkpoint_interval") host_checkpoint_interval=number(1,86400);
            else if (k=="checkpoint_interval") checkpoint_interval=number(1,86400,true);
            else if (k=="card_booking") {if(v!="0" && v!="1") throw std::runtime_error("card_booking needs 0 or 1");booking=v=="1";}
            else if (k=="booking_ledger") ledger=posix(v);
            else if (k=="dma_stop_latch") latch=posix(v);
            else if (k=="ledger_fault_timeout") ledger_fault_timeout=number(1,DBL_MAX);
            else if (k=="booking_suspend_timeout") booking_suspend_timeout=number(1,10800);
            else if (k=="bodies") bodies=number(1,INT_MAX,true);
            else throw std::runtime_error("unknown config key: "+k);
        }
        if (!f.eof()) throw std::runtime_error("cannot read config");
        if (package.is_relative()) package=file.parent_path()/package;
        package=fs::absolute(package);
        if (ledger.is_relative()) ledger=file.parent_path()/ledger;
        if (latch.is_relative()) latch=file.parent_path()/latch;
        if (app.empty() || app=="." || app==".." || app.find('/')!=app.npos ||
            app.find(char(92))!=app.npos || app.find(char(13))!=app.npos || app.find(char(10))!=app.npos)
            throw std::runtime_error("app must be a basename");
        if (base.size()<2 || base[0]!='/' || base.find_first_not_of("/abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-. ")!=base.npos)
            throw std::runtime_error("remote_base must be an absolute directory");
        for (const auto& part:fs::path(base)) if (part==".." || part==".") throw std::runtime_error("unsafe remote_base");
        while (base.size()>1 && base.back()=='/') base.pop_back();
        if (base=="/") throw std::runtime_error("unsafe remote_base");
    }
};
#include "knc_turn.h"
static std::function<void()> graphics_tick, graphics_wait;
// Set only during a best-effort periodic copy: a true return abandons the child.
static std::function<bool()> copy_cancel;
static bool copy_cancelled=false;
struct AbortRequest {};
static bool cleaning_abort=false;
static bool abort_requested() {
    BOINC_STATUS status;
    boinc_get_status(&status);
    return status.abort_request;
}
// No local shell interpolation. Every child is timed, including a hung scp.
// With err, the child's stderr is captured too, then still forwarded to ours.
static int command(const std::vector<std::string>& args, double timeout, std::string& out, std::string* err=nullptr) {
    std::string pattern=(fs::path(getenv("TMPDIR") ? getenv("TMPDIR") : ".")/"knc-command.XXXXXX").string();
    std::vector<char> temp(pattern.begin(),pattern.end()); temp.push_back(0);
    std::vector<char> errtemp=temp;
    int fd=mkstemp(temp.data()); if (fd<0) throw std::runtime_error("mkstemp failed");
    int errfd=-1;
    if (err && (errfd=mkstemp(errtemp.data()))<0) {close(fd); unlink(temp.data()); throw std::runtime_error("mkstemp failed");}
    std::vector<char*> av; for (auto& a:args) av.push_back(const_cast<char*>(a.c_str())); av.push_back(nullptr);
    pid_t child=fork();
    if (child<0) {
        close(fd); unlink(temp.data());
        if (errfd>=0) {close(errfd); unlink(errtemp.data());}
        throw std::runtime_error("fork failed");
    }
    if (!child) {
        setpgid(0,0); dup2(fd,STDOUT_FILENO); close(fd);
        if (errfd>=0) {dup2(errfd,STDERR_FILENO); close(errfd);}
        int nullfd=open("/dev/null",O_RDONLY); if (nullfd>=0) {dup2(nullfd,STDIN_FILENO); close(nullfd);}
        execvp(av[0],av.data()); _exit(255); // No remote exit status if the client cannot start.
    }
    close(fd); if (errfd>=0) close(errfd);
    setpgid(child,child);
    int status=0; auto start=Clock::now();
    while (waitpid(child,&status,WNOHANG)==0) {
        if ((!cleaning_abort && abort_requested()) ||
            std::chrono::duration<double>(Clock::now()-start).count()>(cleaning_abort?std::min(timeout,8.):timeout)) {
            kill(-child,SIGKILL); kill(child,SIGKILL); waitpid(child,&status,0); break;
        }
        if (copy_cancel && copy_cancel()) {
            copy_cancelled=true;
            kill(-child,SIGKILL); kill(child,SIGKILL); waitpid(child,&status,0); break;
        }
        if (graphics_tick) graphics_tick();
        boinc_sleep(.05);
    }
    out=read(temp.data()); unlink(temp.data());
    if (err) {*err=read(errtemp.data()); unlink(errtemp.data()); std::cerr<<*err<<std::flush;}
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}
class Card {
    const Config& c;
    fs::path fake;
    bool checkpoint_saved=false;
    mutable bool best_effort=false; // periodic copy: one attempt per operation
    std::vector<std::string> options(bool copy) const {
        std::vector<std::string> a{posix(copy?c.scp:c.ssh).string()};
        // -O: legacy protocol; -T: OpenSSH 9.x rejects quoted remote names in legacy downloads ("filename does not match request").
        if (copy) {a.push_back("-O"); a.push_back("-T");} else a.push_back("-T");
        // The project pin is the only trust source (S13-08): no global or command
        // sources, ED25519 only, and no learning of keys the card offers.
        for (auto s:{"BatchMode=yes","StrictHostKeyChecking=yes","ConnectionAttempts=1","GlobalKnownHostsFile=none",
                     "KnownHostsCommand=none","HostKeyAlgorithms=ssh-ed25519","UpdateHostKeys=no"}) {a.push_back("-o"); a.push_back(s);}
        // Quoted: OpenSSH splits an unquoted value at spaces into several files.
        a.insert(a.end(),{"-o","UserKnownHostsFile=\""+native(posix(c.known_hosts))+"\""});
        a.insert(a.end(),{"-o","ConnectTimeout="+std::to_string(c.connect),"-i",native(posix(c.key))});
        return a;
    }
    // A refused host key is final for this start; a transport error may be retried.
    int transport(const std::vector<std::string>& a,double timeout,std::string& out) const {
        std::string err;
        int status=command(a,timeout,out,&err);
        if (status!=0 && err.find("Host key verification failed")!=err.npos) {
            std::string offered;
            auto at=err.find("SHA256:");
            if (at!=err.npos) offered=err.substr(at,err.find_first_of(". \r\n",at)-at);
            // OpenSSH names a different key for a pinned host "REMOTE HOST IDENTIFICATION
            // HAS CHANGED" and shows its fingerprint; anything else is a pin problem.
            if (err.find("IDENTIFICATION HAS CHANGED")!=err.npos || !offered.empty())
                throw HostKeyMismatch("card host key does not match the pinned key in "+c.known_hosts+
                    (offered.empty()?"":" (card offered "+offered+")")+
                    "; the card was probably rebooted without the persistent key: see docs/card-host-key.md");
            throw HostKeyMismatch("no usable ED25519 key for "+c.host+" in the pin "+c.known_hosts+
                " (missing entry, host name that does not match the pin, or unreadable file); "
                "re-run the installer: see docs/card-host-key.md");
        }
        return status;
    }
    template<class F> void retry(const std::string& operation, F action) const {
        const int retries=best_effort?0:c.retries;
        for (int n=0;n<=retries;++n) {
            if (!cleaning_abort && abort_requested()) throw AbortRequest{};
            if ((fake.empty() || !fs::exists(fake/".unreachable")) && action()) return;
            if (!cleaning_abort && !best_effort && graphics_wait) graphics_wait();
            log(operation+" failed (attempt "+std::to_string(n+1)+"/"+std::to_string(retries+1)+")");
            if (cleaning_abort) throw Unreachable(operation+" failed during abort");
            if (abort_requested()) throw AbortRequest{};
            if (n<retries) boinc_sleep(std::min(c.poll,1.0));
        }
        throw Unreachable("card unreachable: "+operation+" exhausted retry_limit="+std::to_string(retries));
    }
public:
    std::string dir;
    Card(const Config& config,const fs::path& fake_dir):c(config),fake(fake_dir) {
        if (!fake.empty()) {fake=fs::absolute(fake); fs::create_directories(fake);}
        else {
            if (c.known_hosts.empty()) throw SetupFault("known_hosts required: the project's pinned card host key");
            if (!fs::is_regular_file(posix(c.known_hosts)))
                throw SetupFault("known_hosts file missing: "+c.known_hosts);
            auto safe=[](const std::string& s){return !s.empty() && s[0]!='-' && s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")==s.npos;};
            if (!safe(c.host) || !safe(c.user) || c.key.empty()) throw SetupFault("host, user and ssh_key required");
        }
        const std::string prefix=base();
        dir=trim(read("knc_remote"));
        if (!dir.empty()) {
            try {validate(dir);}
            catch (const UnsafeCleanup&) {
                throw SetupFault("remote_base "+prefix+" does not match knc_remote: "+dir);
            }
        } else {
            dir=prefix+"/task-"+std::to_string(getpid())+"-"+std::to_string(std::chrono::system_clock::now().time_since_epoch().count());
        }
    }
    std::string base() const {return fake.empty()?c.base:fake.string();}
    void validate(const std::string& path) const {
        const auto prefix=base()+"/task-";
        const auto sep=path.find('-',prefix.size());
        if (path.rfind(prefix,0)!=0 || sep==path.npos || sep==prefix.size() || sep+1==path.size() ||
            path.find_first_not_of("0123456789",prefix.size())!=sep ||
            path.find_first_not_of("0123456789",sep+1)!=path.npos)
            throw UnsafeCleanup("invalid remote directory in saved lease");
    }
    std::string exec(const std::string& script,bool cleanup=false) const {
        std::string out;
        retry("remote command",[&]{
            auto a=fake.empty()?options(false):std::vector<std::string>{"/bin/bash","-c"};
            if (fake.empty()) a.insert(a.end(),{"--",c.user+"@"+c.host});
            a.push_back(script);
            int status=fake.empty()?transport(a,c.connect+5,out):command(a,c.connect+5,out);
            if (cleanup && status<0) {
                if (!cleaning_abort && abort_requested()) throw AbortRequest{};
                throw Unreachable("cleanup command timed out or was interrupted; remote outcome unknown");
            }
            // OpenSSH reserves 255 for transport errors. Other positive
            // statuses come from the remote shell, including syntax errors.
            if (cleanup && status>0 && status!=255)
                throw UnsafeCleanup("cleanup failed (exit "+std::to_string(status)+"): "+trim(out));
            return status==0;
        }); return out;
    }
    void copy(const fs::path& local,const std::string& remote,bool upload,std::uintmax_t bytes=0) const {
        retry(upload?"upload":"download",[&]{
            if (!fake.empty()) {
                std::error_code ec; fs::copy_file(upload?local:fs::path(remote),upload?fs::path(remote):local,fs::copy_options::overwrite_existing,ec);
                return !ec;
            }
            auto a=options(true); a.push_back("--");
            std::string r=c.user+"@"+c.host+":"+quote(remote);
            a.push_back(upload?native(local):r); a.push_back(upload?r:native(local));
            // Allow one extra second per MiB of checkpoint data, plus startup.
            // The measured card upload rate was 3.3 MiB/s.
            double timeout=c.connect+30+bytes/(1024.*1024.);
            // A periodic copy holds the poll loop for at most about one interval.
            if (best_effort) timeout=std::min(timeout,std::max(c.host_checkpoint_interval,c.connect+30.));
            std::string out; return transport(a,timeout,out)==0;
        });
    }
    bool save_checkpoint(const std::string& path) {
        // The writer closes its temporary file and renames it over path. A hard
        // link in the private task directory pins that version across scp retries.
        const std::string source=quote(path), pin="files/host-checkpoint";
        if (checkpoint_saved && fs::exists("knc_checkpoint") &&
            trim(at("if test "+source+" -ef "+pin+"; then echo same; fi"))=="same") return true;
        auto size=trim(at("if test -f "+source+"; then "
            "if ! test "+source+" -ef "+pin+"; then "
                "ln -f -- "+source+" "+pin+" || { test ! -e "+source+"; exit $?; }; "
            "fi; stat -c %s "+pin+"; fi"));
        if (size.empty()) return false; // No published file, or the app removed it on completion.
        checkpoint_saved=false; // the pin now names a version not yet in the slot
        std::uintmax_t bytes=0;
        std::istringstream input(size);
        if (size.find_first_not_of("0123456789")!=size.npos || !(input>>bytes) || !bytes)
            throw Unreachable("invalid card checkpoint size: "+size);

        auto start=Clock::now();
        struct Partial {~Partial(){std::error_code ec; fs::remove("knc_checkpoint.tmp",ec);}} partial;
        copy("knc_checkpoint.tmp",dir+"/"+pin,false,bytes);
        std::error_code ec;
        if (fs::file_size("knc_checkpoint.tmp",ec)!=bytes || ec)
            throw Unreachable("incomplete checkpoint download; remote lease retained");
        fs::rename("knc_checkpoint.tmp","knc_checkpoint",ec);
        if (ec) throw Unreachable("cannot publish slot checkpoint: "+ec.message());
        boinc_checkpoint_completed();
        checkpoint_saved=true;
        log("checkpoint saved: "+size+" bytes in "+
            std::to_string(std::chrono::duration<double>(Clock::now()-start).count())+" seconds");
        return true;
    }
    enum class Periodic {saved,none,abandoned,failed};
    // Optional copy while the app runs: one attempt per operation, capped deadline,
    // abandoned when cancel() turns true. The previous slot checkpoint stays.
    Periodic periodic_checkpoint(const std::string& path,std::function<bool()> cancel) {
        struct Mode {
            const Card& card;
            ~Mode(){card.best_effort=false; copy_cancel=nullptr;}
        } mode{*this};
        best_effort=true; copy_cancel=std::move(cancel); copy_cancelled=false;
        try {return save_checkpoint(path)?Periodic::saved:Periodic::none;}
        catch (const std::exception& e) {
            if (copy_cancelled) {log("periodic checkpoint copy abandoned for a client request");return Periodic::abandoned;}
            log(std::string("periodic checkpoint copy failed: ")+e.what()+"; previous slot checkpoint kept");
            return Periodic::failed;
        }
    }
    bool snapshot(const fs::path& local) const {
        if (!fake.empty()) {
            std::error_code ec;
            fs::copy_file(fs::path(dir)/"snapshot",local,fs::copy_options::overwrite_existing,ec);
            return !ec;
        }
        auto a=options(true); a.push_back("--");
        a.push_back(c.user+"@"+c.host+":"+quote(dir+"/snapshot")); a.push_back(native(local));
        std::string out; return transport(a,c.connect+5,out)==0;
    }
    std::string at(const std::string& script) const {return exec("cd "+quote(dir)+" && { "+script+"; }");}
    void signal(const char* sig) const {
        at("p=$(cat pid); case $p in ''|*[!0-9]*) exit 2;; esac; kill -"+std::string(sig)+" \"$p\"");
        log(std::string("signal ")+sig);
    }
    bool directory_exists() const {
        return trim(exec("if test -d "+quote(dir)+"; then echo yes; fi"))=="yes";
    }
    void kill_and_clean(const std::string& path) const {
        validate(path);
        // A PID in an old lease may have been reused. Only signal a process
        // whose physical working directory still belongs to this task.
        // The supervisor publishes exit after closing the app's streams.
        // Give it time to finish writing before removing its directory.
        auto killed=exec("d="+quote(path)+R"SH(
refuse() { echo "$1"; exit 1; }
test ! -L "$d" || refuse 'symlink task directory'
if test -d "$d" && { test -e "$d/pid" || test -L "$d/pid" || test -f "$d/exit"; }; then
    cd "$d" || refuse 'cannot enter task directory'
    if test -d started && ! test -f exit; then
        test -f pid && test ! -L pid || refuse 'unusable pid file'
        p=$(cat pid) || refuse 'unreadable pid'
        case "$p" in ''|0|1|*[!0-9]*) refuse 'invalid pid';; esac
        if kill -0 "$p" 2>/dev/null; then
            cwd=$(readlink "/proc/$p/cwd") || refuse 'cannot read process cwd'
            if test "$cwd" = "$(pwd -P)"; then
                kill -KILL "$p" || refuse 'kill failed'
                for n in 1 2 3 4 5; do test -f exit && break; sleep 1; done
                echo killed
            else
                refuse 'process cwd does not match lease'
            fi
        fi
    fi
    cd / || refuse 'cannot leave task directory'
else
    # Linux appends " (deleted)" to an unlinked cwd. With a missing pid on
    # quit, the supervisor and its child can still have the original cwd.
    base=$(cd -P -- "${d%/*}" && pwd -P) || base=${d%/*}
    target=$base/${d##*/}
    # List cwd links in one process. PIDs may disappear during the listing.
    # Require our own link as evidence that we could enumerate /proc.
    links=$(LC_ALL=C QUOTING_STYLE=literal ls -ldnq -- /proc/[0-9]*/cwd 2>/dev/null)
    case "$links" in *" /proc/$$/cwd -> "*) ;; *) refuse 'cannot list process cwd links';; esac
    while IFS= read -r line; do
        case "$line" in *" -> $target"|*" -> $target (deleted)") ;; *) continue;; esac
        link=${line%%" -> "*}
        p=${link##*" /proc/"}
        p=${p%/cwd}
        case "$p" in ''|0|1|*[!0-9]*) continue;; esac
        # The listing is only a shortlist. Verify the current literal cwd
        # before signalling, including Linux's suffix for an unlinked cwd.
        cwd=$(readlink "/proc/$p/cwd" 2>/dev/null) || continue
        case "$cwd" in "$target"|"$target (deleted)")
            kill -KILL "$p" 2>/dev/null || ! kill -0 "$p" 2>/dev/null || refuse 'kill survivor failed'
            echo killed;;
        esac
    done <<KNC_LINKS
$links
KNC_LINKS
fi
rm -rf -- "$d" || refuse 'cannot remove task directory'
)SH",true);
        if (killed.find("killed")!=std::string::npos) log("signal KILL");
    }
};
struct State {unsigned generated=0,total=0; bool steps=false; double progress=0; int exit=-1; bool live=false,checkpoint=false,pid=false,snapshot=false,started=false;};
static State state(const Card& card) {
    auto text=card.at("if test -d started; then echo started 1; fi; "
        "if test -f exit; then printf 'exit '; cat exit; fi; "
        "if test -f pid && test ! -L pid; then p=$(cat pid); case $p in ''|0|1|*[!0-9]*) echo started 1;; *) echo pid 1; "
        "if kill -0 \"$p\" 2>/dev/null; then echo live 1; fi;; esac; fi; "
        "if test -f generation; then printf 'generation '; cat generation; fi; "
        "if test -f progress; then printf 'progress '; cat progress; fi; "
        "if test -f snapshot; then echo snapshot 1; fi; "
        "if test -f checkpoint.ready; then echo checkpoint 1; fi; true");
    State s; std::istringstream in(text); std::string k; double v;
    while (in>>k>>v) {
        if (!std::isfinite(v)) throw std::runtime_error("non-finite remote status");
        if (k=="exit") {if (v<0 || v>255 || v!=std::floor(v)) throw std::runtime_error("invalid exit status"); s.exit=int(v);}
        else if (k=="started") s.started=v==1;
        else if (k=="live") s.live=v==1; else if (k=="pid") s.pid=v==1;
        else if (k=="snapshot") s.snapshot=v==1;
        else if (k=="checkpoint") s.checkpoint=v==1;
        else if (k=="generation") {
            double total; if (!(in>>total) || !std::isfinite(total) || v<0 || total<1 || v>total || total>UINT32_MAX || v!=floor(v) || total!=floor(total))
                throw std::runtime_error("invalid generation progress");
            s.generated=unsigned(v);s.total=unsigned(total);
        }
        else if (k=="progress") {s.steps=true;s.progress=std::clamp(v,0.0,1.0);}
    }
    return s;
}
static fs::path resolved(const char* logical) {
    char name[4096]; int rc=boinc_resolve_filename(logical,name,sizeof(name));
    if (rc) throw std::runtime_error(std::string("resolve failed: ")+logical);
    return fs::absolute(posix(name));
}
// File operands from the pinned nbody/src/main.c popt table. Keep strings
// such as visualizer-args opaque; they are not filenames.
struct TaskFile { fs::path local; std::string remote; bool input=false,output=false,executable=false,optional_output=false; };
struct Task {
    std::vector<std::string> args;
    std::vector<TaskFile> files;
    std::string checkpoint;
    Task(std::vector<std::string> incoming,const Config& c,const Card& card) {
        if (incoming.empty()) incoming={"-f","params.lua","-h","input.hist","-z","histogram.txt",
            "--seed","670828913","--print-histogram",std::to_string(c.bodies)};
        auto file=[&](const std::string& name,char kind) {
            if (name.empty()) throw std::runtime_error("empty task filename");
            auto local=resolved(name.c_str()).lexically_normal();
            auto it=std::find_if(files.begin(),files.end(),[&](const TaskFile& f){return f.local==local;});
            if (it==files.end()) {
                files.push_back({local,card.dir+"/files/"+std::to_string(files.size())});
                it=files.end()-1;
            }
            if (kind=='i' || kind=='v') it->input=true;
            if (kind=='o' || kind=='a') it->output=true;
            if (kind=='v') it->executable=true;
            if (kind=='c') {checkpoint=it->remote; it->optional_output=true;}
            return it->remote;
        };
        const std::map<std::string,char> rules={
            {"input-file",'i'},{"histogram-file",'i'},{"match-histogram",'i'},
            {"histoout-file",'o'},{"output-file",'o'},{"checkpoint",'c'},{"visualizer-bin",'v'}};
        const std::map<char,std::string> shorts={{'f',"input-file"},{'h',"histogram-file"},
            {'s',"match-histogram"},{'z',"histoout-file"},{'o',"output-file"},{'c',"checkpoint"},
            {'w',"checkpoint-interval"},{'n',"nthreads"},{'e',"seed"},{'d',"device"},{'p',"p"}};
        auto takes_value=[&](const std::string& key) {
            return rules.count(key) || key=="checkpoint-interval" || key=="nthreads" ||
                key=="snapshot-interval" || key=="seed" || key=="device" || key=="platform" || key=="np" || key=="visualizer-args";
        };
        bool threads=false,interval=false,options=true;
        for (size_t i=0;i<incoming.size();++i) {
            std::string arg=incoming[i];
            if (options && arg=="--") { options=false; args.push_back(arg); continue; }
            if (options && arg.size()>1 && arg[0]=='-') {
                std::string key; size_t value_at=std::string::npos;
                if (arg.rfind("--",0)==0 || arg=="-np" || arg.rfind("-np=",0)==0) {
                    size_t start=arg[1]=='-'?2:1, eq=arg.find('=');
                    key=arg.substr(start,eq==arg.npos?arg.npos:eq-start);
                    if (eq!=arg.npos) value_at=eq+1;
                } else {
                    // popt short clusters: stop at the first option taking an operand.
                    for (size_t j=1;j<arg.size();++j) {
                        auto it=shorts.find(arg[j]);
                        if (it!=shorts.end() && takes_value(it->second)) {
                            key=it->second;
                            if (j+1<arg.size()) value_at=j+1;
                            break;
                        }
                    }
                }
                threads |= key=="nthreads"; interval |= key=="checkpoint-interval";
                if (takes_value(key)) {
                    auto rule=rules.find(key);
                    if (value_at!=arg.npos) {
                        if (rule!=rules.end()) arg=arg.substr(0,value_at)+file(arg.substr(value_at),rule->second);
                        else if (key=="nthreads") arg=arg.substr(0,value_at)+std::to_string(c.threads);
                        args.push_back(arg);
                    } else {
                        args.push_back(arg);
                        if (++i==incoming.size()) throw std::runtime_error("missing operand: "+arg);
                        args.push_back(key=="nthreads"?std::to_string(c.threads):
                            rule==rules.end()?incoming[i]:file(incoming[i],rule->second));
                    }
                    continue;
                }
                args.push_back(arg); continue;
            }
            // popt's POSIXMEHARDER ends option parsing at the first positional value.
            options=false;
            auto local=resolved(arg.c_str());
            args.push_back(fs::is_regular_file(local)?file(arg,'a'):arg);
        }
        // Prepend defaults so POSIX parsing cannot mistake them for Lua parameters.
        std::vector<std::string> defaults={"--snapshot-interval",std::to_string(c.snapshot_interval)};
        if (checkpoint.empty()) {checkpoint=card.dir+"/checkpoint"; defaults.insert(defaults.end(),{"--checkpoint",checkpoint});}
        if (!interval) defaults.push_back("--checkpoint-interval="+std::to_string(int(c.checkpoint_interval)));
        if (!threads) defaults.insert(defaults.end(),{"--nthreads",std::to_string(c.threads)});
        args.insert(args.begin(),defaults.begin(),defaults.end());
    }
    void stage(const Card& card) const {
        card.at("mkdir -p files");
        for (const auto& f:files) {
            if (f.input || fs::is_regular_file(f.local)) card.copy(f.local,f.remote,true);
            if (f.executable) card.at("chmod u+x "+quote(f.remote));
        }
    }
    void collect(const Card& card) const {
        for (const auto& f:files) {
            if (f.output || (f.optional_output && !card.at("if test -f "+quote(f.remote)+"; then echo yes; fi").empty()))
                card.copy(f.local,f.remote,false);
        }
    }
};
// Graphics failures must never turn a science task into a failed workunit.
class Graphics {
    knc_graphics* memory;
    knc_snapshot frame={};
    Clock::time_point fetched=Clock::now()-std::chrono::hours(1), beat=fetched;
public:
    uint32_t status=KNC_WAITING,generated=0,total=0;
    Graphics():memory((knc_graphics*)boinc_graphics_make_shmem(KNC_GRAPHICS_NAME,sizeof(knc_graphics))) {
        frame.magic=KNC_SNAPSHOT_MAGIC; frame.version=1; frame.size=sizeof(frame);
        if (!memory) log("graphics mapping unavailable");
        publish();
    }
    void publish() {
        if (!memory) return;
        uint32_t seq=__atomic_load_n(&memory->sequence,__ATOMIC_RELAXED);
        __atomic_store_n(&memory->sequence,seq+1,__ATOMIC_SEQ_CST);
        memory->magic=KNC_GRAPHICS_MAGIC; memory->version=1; memory->size=sizeof(*memory);
        memory->status=status; memory->generation_done=generated;memory->generation_total=total;memory->reserved=0;memory->snapshot=frame;
        __atomic_thread_fence(__ATOMIC_SEQ_CST);
        __atomic_store_n(&memory->sequence,seq+2,__ATOMIC_SEQ_CST);beat=Clock::now();
    }
    void heartbeat() {if (Clock::now()-beat>=std::chrono::seconds(1)) publish();}
    void fetch(const Card& card,const State& s,double interval) {
        if (!s.snapshot || (s.exit<0 && std::chrono::duration<double>(Clock::now()-fetched).count()<interval)) return;
        fetched=Clock::now();
        if (!card.snapshot("knc_snapshot.tmp")) return;
        knc_snapshot next={};
        std::ifstream f("knc_snapshot.tmp",std::ios::binary);
        f.read((char*)&next,sizeof(next));
        bool ok=f && f.peek()==EOF && next.magic==KNC_SNAPSHOT_MAGIC && next.version==1 &&
            next.size==sizeof(next) && next.body_count<=KNC_MAX_BODIES && !next.reserved[0] && !next.reserved[1] &&
            std::isfinite(next.sim_time) && std::isfinite(next.fraction_done) &&
            next.fraction_done>=0 && next.fraction_done<=1;
        if(ok) for(uint32_t i=0;i<KNC_MAX_BODIES;i++) {
            auto b=next.bodies[i];
            if(i<next.body_count) ok &= b.type<=KNC_LIGHT && std::isfinite(b.x) && std::isfinite(b.y) && std::isfinite(b.z);
            else ok &= b.x==0 && b.y==0 && b.z==0 && b.type==0;
        }
        f.close();
        if(ok) {frame=next;std::error_code ec;fs::rename("knc_snapshot.tmp","knc_snapshot",ec);publish();}
        else {fs::remove("knc_snapshot.tmp");log("ignored invalid graphics snapshot");}
    }
};
// BOINC may empty an aborted slot before another task can clean its lease.
static fs::path orphan_store(const Config& c) {
    APP_INIT_DATA aid;
    boinc_get_init_data(aid);
    return aid.project_dir[0]?posix(aid.project_dir):c.package;
}
#include "knc_lease.h"
struct Restarts {
    int used=0;
    bool pending=false;
    Restarts() {
        if (!fs::exists("knc_restarts")) return;
        std::ifstream in("knc_restarts");
        if (!(in>>used>>pending) || used<0 || used>100)
            throw AdmissionWait("invalid knc_restarts in task slot");
    }
    void save(bool reset_pending) {
        pending=reset_pending;
        replace_file("knc_restarts",std::to_string(used)+(pending?" 1\n":" 0\n"));
    }
};
// Progress bar: setup and steps are weighted by the time this task actually spent in each, with no per-workunit
// table. Before steps start, setup counts for a fifth of the run (the 40k baseline; the real share is learned
// when steps begin). Once steps run, the step phase is projected as step seconds / step progress, a ratio that
// never needs the body or step count. Wrapper restarts reload the saved seconds and the highest value shown.
struct ProgressMap {
    double floor=0,setup_acc=0,setup=-1,step=0;
    static constexpr double prior_setup=.2;
    ProgressMap() {
        std::ifstream in("knc_progress");
        double f,a,t,e;
        if (in>>f>>a>>t>>e && std::isfinite(f+a+t+e) && f>=0 && f<=1 && a>=0 && e>=0) {floor=f;setup_acc=a;setup=t;step=e;}
    }
    double update(const State& s,double dt) {
        double value;
        if (!s.total || (!s.steps && setup<0)) {
            if (!s.total) return std::max(floor,s.progress);
            setup_acc+=dt;
            value=prior_setup*s.generated/s.total;
        } else {
            if (setup<0) setup=std::max(setup_acc,1.0);
            step+=dt;
            double projected=s.progress>=.01?step/s.progress:setup*(1-prior_setup)/prior_setup;
            value=(setup+step)/(setup+std::max(projected,step));
            value=std::min(value,.99);
        }
        if (s.progress>=1 && s.steps) value=1;
        floor=std::max(floor,std::min(value,1.0));
        return floor;
    }
    void save() const {
        replace_file("knc_progress",std::to_string(floor)+" "+std::to_string(setup_acc)+" "+std::to_string(setup)+" "+std::to_string(step)+"\n");
    }
};
static int defer_setup(Graphics& graphics,const std::exception& fault) {
    log(fault.what());
    graphics.status=KNC_SETUP_FAULT;
    graphics.publish();
    // Give an active graphics reader a frame before releasing the mapping.
    boinc_sleep(1);
    return boinc_temporary_exit(3600,fault.what(),true);
}
static int finish_abort(Lease* lease,Turn* turn,Graphics& graphics) {
    cleaning_abort=true;
    graphics.status=KNC_FINISHED;graphics.publish();
    try {
        if(lease && lease->owned){
            replace_file("knc_aborted",lease->record.dir+"\n");
            try {lease->clean();}
            catch(const Unreachable& e){
                log("abort recorded orphan "+lease->record.dir+": "+e.what());
                return finish_with_notice(202);
            }
            catch(const HostKeyMismatch& e){
                // The card cannot be trusted now; a later task cleans the recorded orphan.
                log("abort recorded orphan "+lease->record.dir+": "+e.what());
                return finish_with_notice(202);
            }
            catch(const CleanupDeferred& e){
                log("abort recorded orphan "+lease->record.dir+": "+e.what());
                return finish_with_notice(202);
            }
            lease->release("aborted");
            fs::remove("knc_aborted");
            log("remote cleaned on abort");
        } else if(lease) lease->finish_turn("aborted");
        else if(turn) close_with_retry([&]{turn->finish("aborted");});
        log("abort acknowledged");
        return finish_with_notice(202);
    } catch(const std::exception& e){
        log(e.what());return boinc_temporary_exit(60,e.what(),true);
    }
}
static void forward_science() {
    // Real 196/mt results declare no output files. BOINC sends this
    // process's stderr to the validator, not our private diagnostic file.
    // Forward the complete stream, including all present/future science
    // tags, without parsing, rounding or inventing a result on failure.
    std::ifstream science(resolved("nbody_stderr.txt"),std::ios::binary);
    if (!science) throw std::runtime_error("cannot read downloaded science stderr");
    char buffer[8192];
    while (science.read(buffer,sizeof(buffer)) || science.gcount())
        std::cerr.write(buffer,science.gcount());
    std::cerr.flush();
    if (science.bad() || !std::cerr) throw std::runtime_error("cannot forward science stderr");
}
static int finish_collected(bool replay) {
    try {
        if (replay) {
            // BOINC appends to slot stderr on restart. Remove a partial or full
            // prior report before forwarding so the validator gets one copy.
            std::uintmax_t offset;
            if (!(std::ifstream("knc_collected")>>offset))
                throw std::runtime_error("cannot read collected result marker");
            if (fs::file_size(STDERR_FILE)>offset) fs::resize_file(STDERR_FILE,offset);
        }
        forward_science();
    } catch(const std::exception& e){
        log(e.what());
        return boinc_temporary_exit(60,e.what(),true);
    }
    for(auto file:{"knc_restarts","knc_checkpoint"}){
        std::error_code ec;
        fs::remove(file,ec);
        if(ec) log("cannot remove "+std::string(file)+": "+ec.message());
    }
    boinc_fraction_done(1);
    log("finished");
    return finish_with_notice(0);
}
struct QuitRequest {};
int main(int argc,char** argv) {
    BOINC_OPTIONS opt; boinc_options_defaults(opt); opt.direct_process_action=0; opt.normal_thread_priority=1;
    if (boinc_init_options(&opt)) return 2;
    Graphics graphics;
    graphics_tick=[&]{graphics.heartbeat();};
    graphics_wait=[&]{graphics.status=KNC_WAITING;graphics.publish();};
    std::unique_ptr<Turn> turn;
    std::unique_ptr<Config> configuration;
    std::unique_ptr<Card> remote;
    std::unique_ptr<Lease> lease;
    auto close_idle_turn=[&](const char* reason) {
        if (lease && !turn->retain) lease->finish_turn(reason);
    };
    try {
        // BOINC clears the slot when it retires the task. Until then a restart
        // can report the local result even if the card remains unreachable.
        if (fs::exists("knc_collected")) return finish_collected(true);
        fs::path fake;
        int first=1;
        if (argc>1 && std::string(argv[1])=="--fake-card") {
            if (argc<3) throw std::runtime_error("--fake-card needs DIR");
            fake=posix(argv[2]); first=3;
        }
        std::vector<std::string> incoming(argv+first,argv+argc);
        char executable[4096];
        ssize_t length=readlink("/proc/self/exe",executable,sizeof(executable)-1);
        if (length<0 || size_t(length)>=sizeof(executable)-1)
            throw std::runtime_error("cannot locate wrapper executable");
        executable[length]=0;
        fs::path exe=fs::path(executable).parent_path();
        fs::path cfg=fs::exists("knc_wrapper.cfg")?fs::absolute("knc_wrapper.cfg"):exe/"knc_wrapper.cfg";
        try {configuration=std::make_unique<Config>(cfg,exe);}
        catch (const std::exception& e) {throw SetupFault(cfg.string()+": "+e.what());}
        Config& c=*configuration;
        auto profile=trim(read(c.package/"release-profile.txt"));
        if (profile=="release" || profile=="release-exact") log("release_profile="+profile);
        remote=std::make_unique<Card>(c,fake);Card& card=*remote;
        Task task(incoming,c,card);
        bool leased=fs::exists("knc_remote");
        turn=std::make_unique<Turn>(c);
        turn->retain=leased;
        lease=std::make_unique<Lease>(c,card,*turn);
        auto release_lease=[&](const char* reason) {
            // Admission can be interrupted with an app already stopped. Its
            // periodic checkpoint is atomically published by the card app.
            if (lease->owned && lease->record.phase!="close") {
                if (card.directory_exists()) card.save_checkpoint(task.checkpoint);
                lease->clean();
            }
            turn->retain=false;
            if(lease->owned) lease->release(reason);
            else lease->finish_turn(reason);
        };
        auto admission=[&](bool suspended_on_entry=false) {
            auto paused=Clock::now();
            auto fault_since=Clock::time_point{};
            std::string previous;
            while (true) {
                BOINC_STATUS b;boinc_get_status(&b);
                if(b.abort_request) throw AbortRequest{};
                if(b.quit_request||b.no_heartbeat){
                    if(turn->retain) release_lease("quit during admission");
                    else lease->finish_turn("quit");
                    throw QuitRequest{};
                }
                std::string blocked;
                bool ledger_error=false;
                unsigned waiting_status=KNC_WAITING;
                try {
                    if (!b.suspended) {
                        if (turn->ready()) return;
                        if (fs::exists(c.latch)) {blocked="dma_stop_latch present: "+c.latch.string();waiting_status=KNC_WAIT_LATCH;}
                        else {blocked="waiting for a foreign booking turn";waiting_status=KNC_WAIT_TURN;}
                        paused=Clock::now();
                    } else if (std::chrono::duration<double>(Clock::now()-paused).count()>=c.booking_suspend_timeout ||
                               (suspended_on_entry && !turn->saved_id().empty()))
                        turn->finish("long suspension");
                } catch (const AdmissionWait& e) {
                    ledger_error=true;blocked=e.what();waiting_status=KNC_WAIT_LEDGER;
                } catch (const SetupFault&) {
                    if (lease->owned) release_lease("setup-fault");
                    throw;
                }
                if (blocked!=previous) {
                    if (!blocked.empty()) log("awaiting admission: "+blocked);
                    previous=blocked;
                }
                if (ledger_error) {
                    if(fault_since==Clock::time_point{}) fault_since=Clock::now();
                    if(std::chrono::duration<double>(Clock::now()-fault_since).count()>=c.ledger_fault_timeout){
                        if(lease->owned) release_lease("ledger fault timeout");
                        throw SetupFault(blocked);
                    }
                } else if(!b.suspended) fault_since={};
                graphics.status=b.suspended && !ledger_error?KNC_SUSPENDED:waiting_status;graphics.publish();
                boinc_sleep(.1);
            }
        };
        Restarts restarts;
        if(leased && trim(read("knc_aborted"))==card.dir) {
            admission();
            log("same-slot abort cleanup");
            return finish_abort(lease.get(),turn.get(),graphics);
        }
        if(leased && lease->record.phase!="active"){
            if(lease->record.phase=="cleanup") {admission();lease->clean();}
            if(!lease->release("deferred cleanup")) throw AdmissionWait("turn close pending");
            lease->record.failures=0;lease->record.phase="active";
            leased=false;turn->retain=false;
        }
        bool has_dir=leased && card.directory_exists();
        if (has_dir) {
            auto prior=state(card);
            turn->retain=(prior.exit<0 && (prior.started || prior.live));
            if(prior.exit<0 && prior.live) card.signal("STOP");
        } else turn->retain=leased;
        admission();
        clean_orphans(c,card,*turn,[&]{admission();});
        admission();
        auto create_dir=[&] {
            // Check the card's identity before publishing a new lease: a refused
            // host key then leaves the slot and the project exactly as they were.
            if (!lease->owned) card.exec("true");
            lease->record.phase="active";lease->record.failures=0;
            lease->create();
            card.exec("test -d "+quote(card.dir)+" || mkdir "+(fake.empty()?"-p -- ":"-- ")+quote(card.dir));
        };
        auto reset_attempt=[&] {
            if(lease->owned) lease->clean();
            create_dir();
            restarts.save(false);
        };
        if (restarts.pending) reset_attempt();
        else if (!has_dir) {
            if (leased) {
                log("lost card directory "+card.dir+"; checking for surviving processes");
                lease->clean();
            }
            create_dir();
        }
        auto launch=[&] {
            if (!fs::is_regular_file(c.package/c.app))
                throw SetupFault("card package missing app: "+(c.package/c.app).string());
            for (const auto& entry:fs::directory_iterator(c.package)) {
                auto name=entry.path().filename().string();
                if (entry.is_regular_file() && (name==c.app || name.find(".so")!=name.npos)) card.copy(entry.path(),card.dir+"/"+name,true);
            }
            task.stage(card);
            if (fs::exists("knc_checkpoint")) {
                card.copy("knc_checkpoint",task.checkpoint,true,fs::file_size("knc_checkpoint"));
                log("checkpoint uploaded for restart");
            }
            std::string run="#!/bin/sh\ncd "+quote(card.dir)+" || exit 125\n";
            run+="export OMP_NUM_THREADS="+std::to_string(c.threads)+" OMP_DYNAMIC=FALSE KNC_WRAPPER_FILES=1 LD_LIBRARY_PATH="+quote(card.dir)+"\n";
            run+="./"+quote(c.app);
            for (const auto& arg:task.args) run+=" "+quote(arg);
            run+=" &\n";
            run+="p=$!\nprintf '%s\n' \"$p\" > pid.tmp\nmv pid.tmp pid\nwait \"$p\"\nr=$?\nprintf '%s\n' \"$r\" > exit.tmp\nmv exit.tmp exit\n";
            write("knc_run.sh",run); card.copy("knc_run.sh",card.dir+"/run.sh",true);
            admission();
            turn->retain=true; // An uncertain launch must retain its ledger turn and remote lease.
            card.at("chmod u+x "+quote(c.app)+" && if mkdir started 2>/dev/null; then nohup sh ./run.sh >stdout.txt 2>stderr.txt </dev/null & fi");
        };
        State s=state(card);
        if (!s.started && !s.pid && s.exit<0) launch();
        else {
            log("reattached remote lease");
            BOINC_STATUS initial; boinc_get_status(&initial);
            if (s.exit<0 && s.live && !initial.suspended) card.signal("CONT");
        }
        graphics.status=KNC_RUNNING; graphics.publish();
        bool suspended=false; auto suspend_since=Clock::now();auto booking_check=Clock::now(); auto last=Clock::now()-std::chrono::hours(1);
        auto last_host_check=Clock::now();
        ProgressMap progress_map; auto progress_tick=Clock::now();
        int periodic_failures=0; // consecutive; 3 disable periodic copies for this invocation
        auto missing_since=Clock::time_point{};
        while (true) {
            graphics.heartbeat();
            BOINC_STATUS b; boinc_get_status(&b);
            if (b.abort_request) throw AbortRequest{};
            if (b.quit_request || b.no_heartbeat) {
                s=state(card);
                // A supervisor may have claimed started before publishing pid.
                auto pid_deadline=Clock::now()+std::chrono::seconds(c.connect+5);
                while (s.started && !s.pid && s.exit<0 && Clock::now()<pid_deadline) {
                    boinc_sleep(.1);
                    s=state(card);
                }
                if (s.exit<0 && s.live && !s.steps) {
                    // No safe simulation step yet. Keep any previous slot checkpoint.
                    lease->clean();
                    turn->retain=false;
                    lease->release("quit during setup");
                    log("quit during setup; card process cleaned");
                    throw QuitRequest{};
                }
                if (s.exit<0 && s.live) {
                    card.at("rm -f checkpoint.ready; touch checkpoint.request");
                    if (suspended) {
                        bool ready=false;
                        try {ready=turn->ready();} catch (const AdmissionWait& e) {log(e.what());}
                        catch (const SetupFault&) {release_lease("setup-fault");throw;}
                        if (!ready) {
                            release_lease("quit during suspension");
                            return 0;
                        }
                        card.signal("CONT");
                    }
                    auto deadline=Clock::now()+std::chrono::duration<double>(c.checkpoint_timeout);
                    do {s=state(card); if (s.checkpoint || s.exit>=0) break; boinc_sleep(.1);} while (Clock::now()<deadline);
                    if (!s.checkpoint && s.exit<0) throw Unreachable("checkpoint request timed out; remote lease retained");
                }
                if (s.exit==0) {log("completion won race with quit"); break;}
                if (s.exit>0 || !s.live) {
                    if (!s.pid && s.exit<0) release_lease("quit before pid");
                    else {
                        // Keep the observed failure for the next start's restart budget.
                        turn->retain=false;
                        lease->finish_turn("quit after app death");
                    }
                    return 0;
                }
                if (s.live) card.signal("STOP"); // freeze the acknowledged checkpoint during transfer
                if (!card.save_checkpoint(task.checkpoint))
                    throw Unreachable("acknowledged checkpoint missing; remote lease retained");
                lease->clean();turn->retain=false;lease->release("quit");log("quit acknowledged"); graphics.status=KNC_FINISHED;graphics.publish(); return 0;
            }
            if (bool(b.suspended)!=suspended) {
                s=state(card);
                if (!b.suspended) admission();
                if (s.live) card.signal(b.suspended?"STOP":"CONT");
                suspend_since=Clock::now();
                suspended=b.suspended;
                graphics.status=suspended?KNC_SUSPENDED:KNC_RUNNING;graphics.publish();
            }
            if(suspended && std::chrono::duration<double>(Clock::now()-suspend_since).count()>=c.booking_suspend_timeout) {
                try {turn->finish("long suspension");}
                catch (const AdmissionWait& e) {
                    // The admission loop bounds a persistent append failure
                    // and services client controls while suspension continues.
                    admission(true);
                } catch (const SetupFault&) {release_lease("setup-fault");throw;}
            }
            if(!suspended && Clock::now()-booking_check>=std::chrono::seconds(1)) {
                booking_check=Clock::now();
                if(turn->renewal_due()) {
                    s=state(card);if(s.live)card.signal("STOP");
                    admission();if(s.live)card.signal("CONT");
                }
            }
            if (std::chrono::duration<double>(Clock::now()-last).count()>=c.poll) {
                s=state(card); last=Clock::now();
                graphics.generated=s.generated;graphics.total=s.total;
                graphics.status=suspended?KNC_SUSPENDED:(!s.steps && s.total?KNC_GENERATING:KNC_RUNNING);graphics.publish();
                auto tick=Clock::now();
                double dt=suspended?0:std::chrono::duration<double>(tick-progress_tick).count();
                progress_tick=tick;
                boinc_fraction_done(progress_map.update(s,std::min(dt,60.0)));
                progress_map.save();
                graphics.fetch(card,s,c.snapshot_interval);
                if (s.exit==0) break;
                // A long checkpoint download can span the entire supervisor
                // grace period. Count only from the first observed absence.
                if (s.live) missing_since={};
                else if (missing_since==Clock::time_point{}) missing_since=Clock::now();
                bool disappeared=!s.live && Clock::now()-missing_since>std::chrono::seconds(c.connect+5);
                if (!suspended && (s.exit>0 || disappeared)) {
                    std::string reason=s.exit>0?"card app exit "+std::to_string(s.exit):
                        "remote PID disappeared without exit status";
                    if (restarts.used>=c.app_restarts) {
                        log(reason+"; app_restart_limit exhausted");
                        if (s.exit>=0) break;
                        throw std::runtime_error(reason);
                    }
                    admission();
                    ++restarts.used;
                    restarts.save(true);
                    log(reason+"; restart "+std::to_string(restarts.used)+"/"+std::to_string(c.app_restarts));
                    reset_attempt();
                    launch();
                    suspended=false;
                    missing_since={};
                }
            }
            if (!suspended && periodic_failures<3 &&
                std::chrono::duration<double>(Clock::now()-last_host_check).count()>=c.host_checkpoint_interval) {
                auto result=card.periodic_checkpoint(task.checkpoint,[]{
                    BOINC_STATUS now; boinc_get_status(&now);
                    return now.quit_request || now.no_heartbeat || now.suspended;
                });
                last_host_check=Clock::now();
                if (result==Card::Periodic::saved) periodic_failures=0;
                else if (result==Card::Periodic::failed && ++periodic_failures==3)
                    log("periodic host checkpoints disabled after 3 consecutive failures");
            }
            boinc_sleep(.05);
        }
        graphics.status=KNC_FINISHED; graphics.publish();
        card.copy(resolved("nbody_stdout.txt"),card.dir+"/stdout.txt",false);
        card.copy(resolved("nbody_stderr.txt"),card.dir+"/stderr.txt",false);
        if (!s.exit) {
            task.collect(card);
            // Keep the completed remote lease intact if the local commit fails.
            try {
                auto offset=fs::file_size(STDERR_FILE);
                replace_file("knc_collected",std::to_string(offset)+"\n");
            } catch(const fs::filesystem_error& e){
                log(e.what());
                return boinc_temporary_exit(60,e.what(),true);
            }
        }
        try {
            lease->clean();
            turn->retain=false;
            lease->release(s.exit?"app-failed":"success");
        } catch(const std::exception& e){
            if(s.exit) throw;
            log("result collected; cleanup deferred: "+std::string(e.what()));
        } catch(const AbortRequest&){
            if(s.exit) throw;
            log("result collected; cleanup interrupted by abort");
        }
        if (!s.exit) return finish_collected(false);
        forward_science();
        log("card app exit "+std::to_string(s.exit));
        return finish_with_notice(s.exit);
    } catch (const QuitRequest&) {
        graphics.status=KNC_FINISHED;graphics.publish();return 0;
    } catch(const CleanupDeferred& e){
        log(e.what());return boinc_temporary_exit(60,cleanup_notice.empty()?e.what():cleanup_notice.c_str(),true);
    } catch (const AbortRequest&) {
        return finish_abort(lease.get(),turn.get(),graphics);
    } catch (const SetupFault& e) {
        close_idle_turn("setup-fault");
        return defer_setup(graphics,e);
    } catch (const AdmissionWait& e) {
        log(e.what());
        close_idle_turn("awaiting admission");
        return boinc_temporary_exit(60,e.what(),true);
    } catch (const Unreachable& e) {
        graphics.status=KNC_FINISHED;graphics.publish();
        log(e.what());
        close_idle_turn("transport-failed");
        boinc_temporary_exit(60,e.what()); return 0;
    } catch (const std::exception& e) {
        graphics.status=KNC_FINISHED;graphics.publish();
        log(e.what());
        if(lease && lease->owned) try{
            lease->clean();
            lease->release("wrapper-failed");
        } catch(const AbortRequest&){return finish_abort(lease.get(),turn.get(),graphics);}
        catch(const SetupFault& cleanup){return defer_setup(graphics,cleanup);}
        catch(const std::exception& cleanup){
            log(cleanup.what());
            return boinc_temporary_exit(60,cleanup.what(),true);
        }
        else close_idle_turn("wrapper-failed");
        return finish_with_notice(1);
    }
}
