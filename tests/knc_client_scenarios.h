// Included by the S2-01 fake client; uses its upstream IPC and Win32 process.
#include "../src/knc_graphics_format.h"
#include <fstream>
#include <sstream>
#include <string>
#include <filesystem>
#include <chrono>
#include <algorithm>
#include <signal.h>
#include <fcntl.h>
#include <sys/cygwin.h>
#include <sys/wait.h>
#include <unistd.h>
static std::string contents(const std::string& file) {
    std::ifstream f(file); return {std::istreambuf_iterator<char>(f),{}};
}
#include "knc_client_s11.h"
static void wrapper_scenario(const char* scenario, SHARED_MEM* shm, APP_CLIENT_SHM& ipc, PROCESS_INFORMATION& pi, const char* command) {
    std::string mode=scenario;
    auto heartbeat=[&] {
        if (!shm->heartbeat.has_msg()) shm->heartbeat.send_msg(
            "<heartbeat><working_set_size>0</working_set_size><max_working_set_size>0</max_working_set_size></heartbeat>");
    };
    auto stopped=[&] {return WaitForSingleObject(pi.hProcess,0)==WAIT_OBJECT_0;};
    auto until=[&](auto predicate,const char* reason) {
        auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(120);
        do {
            heartbeat();
            if(predicate()) return;
            Sleep(100);
        } while(std::chrono::steady_clock::now()<deadline);
        throw std::runtime_error(reason);
    };
    auto wait=[&](auto predicate,const char* reason) {
        until([&] {
            if(predicate()) return true;
            if(!stopped()) return false;
            // The wrapper may exit between the predicate and the process check.
            require(predicate(),reason);
            return true;
        },reason);
    };
    auto exited=[&](DWORD expected,bool finish) {
        wait(stopped,"wrapper exit timeout");
        DWORD code=999; require(GetExitCodeProcess(pi.hProcess,&code) && code==expected,"wrapper exit code");
        require(exists(BOINC_FINISH_CALLED_FILE)==finish,"finish marker semantics");
    };
    auto trace=[&](const char* text) {return contents("knc_wrapper.log").find(text)!=std::string::npos;};
    auto cleaned=[&] {
        require(!exists("knc_remote"),"remote lease remains");
        for (auto& entry:std::filesystem::directory_iterator(getenv("KNC_FAKE_CARD")))
            require(entry.path().filename().string().rfind("task-",0)!=0,"remote task directory remains");
    };
    auto completed=[&] {
        exited(0,true); cleaned();
        require(!contents("result.data").empty(),"resolved histogram output missing");
        require(contents("nbody_stderr.txt").find("search_likelihood")!=std::string::npos,"N-body likelihood missing");
    };
    auto restart_wrapper=[&] {
        CloseHandle(pi.hProcess); pi.hProcess=NULL;
        ipc.reset_msgs();
        STARTUPINFOA si={}; si.cb=sizeof(si);
        std::string restart=command;
        require(CreateProcessA(NULL,restart.data(),NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,NULL,&si,&pi),"restart wrapper");
        CloseHandle(pi.hThread);
    };
    auto crash_wrapper=[&] {
        pid_t wrapper_pid=cygwin_winpid_to_pid(pi.dwProcessId);
        require(wrapper_pid>0 && kill(wrapper_pid,SIGKILL)==0,"kill wrapper");
        wait(stopped,"killed wrapper survived");
        // BOINC uses a Cygwin fcntl write lock for this slot. Wait for
        // crash teardown before giving a new client the same directory.
        until([&] {
            int fd=open(LOCKFILE,O_WRONLY);
            if(fd<0) return errno==ENOENT;
            struct flock lock={};
            lock.l_type=F_WRLCK;
            lock.l_whence=SEEK_SET;
            bool ready=fcntl(fd,F_SETLK,&lock)==0;
            close(fd);
            return ready;
        },"crashed wrapper retained BOINC slot lock");
    };
    auto lease=[] {
        auto path=contents("knc_remote");
        return path.substr(0,path.find_first_of("\r\n"));
    };
    auto wait_notice=[&](unsigned status) {
        void* address=nullptr;
        HANDLE mapping=nullptr;
        wait([&]{mapping=attach_shmem("boinc_knc_nbody_731",&address);return mapping!=nullptr;},"no live admission notice");
        wait([&]{return static_cast<volatile knc_graphics*>(address)->status==status;},"wrong live admission notice");
        detach_shmem(mapping,address);
    };
    if (mode=="setup-quit") {
        wait([&]{return !lease().empty() && !contents(lease()+"/generation").empty();},"generation did not start");
        int pid=std::stoi(contents(lease()+"/pid"));
        auto start=std::chrono::steady_clock::now();
        require(shm->process_control_request.send_msg("<quit/>"),"quit during generation");
        exited(0,false);
        auto elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
        require(elapsed<10,"setup quit exceeded checkpoint_timeout");
        require(kill(pid,0)!=0 && errno==ESRCH,"setup process survived quit");
        cleaned();
        require(!exists("knc_checkpoint") && !exists("boinc_temporary_exit"),"unexpected setup quit state");
        printf("PASS wrapper setup-quit in %.2f seconds, process reaped\n",elapsed);return;
    }
    if (mode=="slow-copy") {
        wait([&]{return exists("knc_checkpoint");},"slow checkpoint copy did not reach slot");
        std::ifstream saved("knc_checkpoint",std::ios::binary);
        saved.seekg(-1,std::ios::end);
        require(exists("replacement-published") && saved.tellg()==21*1024*1024-1 &&
            saved.get()=='A',"inconsistent slow checkpoint copy");
        saved.close();
        std::ofstream("copy-verified").close();
        completed();
        puts("PASS wrapper slow-copy: 34-second download survived concurrent replacement");return;
    }
    if (mode=="periodic-fail") {
        completed();
        auto log=contents("knc_wrapper.log"), tries=contents("copy-failures");
        size_t failures=0;
        for (size_t at=log.find("periodic checkpoint copy failed");at!=log.npos;at=log.find("periodic checkpoint copy failed",at+1)) ++failures;
        require(!exists("boinc_temporary_exit") && !exists("knc_checkpoint.tmp"),"failed periodic copy left a temporary exit or partial file");
        require(failures==3 && std::count(tries.begin(),tries.end(),'\n')==3 && trace("periodic host checkpoints disabled"),
            "periodic copy did not stop after 3 single-attempt failures");
        puts("PASS wrapper periodic-fail: 3 failed periodic copies skipped, task completed");return;
    }
    if (mode=="periodic-suspend") {
        wait([&]{return exists("copy-started");},"periodic copy did not start");
        auto start=std::chrono::steady_clock::now();
        require(shm->process_control_request.send_msg("<suspend/>"),"suspend during periodic copy");
        wait([&]{return trace("signal STOP");},"suspend during periodic copy not applied");
        auto elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
        require(elapsed<0.1+5,"suspend during periodic copy was not applied within poll_interval + 5 s");
        require(trace("periodic checkpoint copy abandoned") && !exists("knc_checkpoint.tmp") && !exists("knc_checkpoint"),
            "abandoned periodic copy left slot state");
        require(shm->process_control_request.send_msg("<resume/>"),"resume after periodic copy");
        wait([&]{return trace("signal CONT");},"card did not resume");
        std::ofstream("resumed").close();
        completed();
        printf("PASS wrapper periodic-suspend: STOP %.2f seconds after suspend, copy abandoned\n",elapsed);return;
    }
    if (mode=="latch-present") {
        wait([&]{return trace(".dma-stop");},"missing latch wait notice");
        for(int i=0;i<70;++i){heartbeat();Sleep(100);}
        require(!stopped() && !exists("boinc_temporary_exit") && lease().empty(),"fresh latch wait exited or staged");
        wait_notice(KNC_WAIT_LATCH);
        auto log=contents("knc_wrapper.log");
        require(log.find("awaiting admission")==log.rfind("awaiting admission"),"repeated latch notice");
        std::filesystem::remove("card/.dma-stop");
        completed();
        auto rows=contents("jobs.jsonl");
        require(std::count(rows.begin(),rows.end(),'\n')==2,"latch wait churned turns");
        puts("PASS wrapper latch-present");return;
    }
    if (mode=="collected-cleanup") {
        namespace fs=std::filesystem;
        exited(0,true);
        auto science=contents("nbody_stderr.txt");
        auto result=contents("result.data");
        require(!result.empty() && science.find("search_likelihood")!=science.npos &&
            contents("stderr.txt").find(science)!=std::string::npos,"collected result was not reported");
        require(trace("symlink task directory") && fs::exists("project/knc_orphan-task-1-1") &&
            !exists("boinc_temporary_exit"),"successful task lost its deferred cleanup");
        // Replay reporting with the refusal removed and the card inaccessible.
        fs::remove("card/task-1-1");
        fs::rename("science-dir","card/task-1-1");
        std::ofstream("card/.unreachable").close();
        fs::remove(BOINC_FINISH_CALLED_FILE);
        auto first_line=science.substr(0,science.find('\n')+1);
        auto returned=contents("stderr.txt");
        fs::resize_file("stderr.txt",returned.find(science)+first_line.size());
        restart_wrapper();
        exited(0,true);
        returned=contents("stderr.txt");
        require(!exists("boinc_temporary_exit") && contents("result.data")==result &&
            returned.find(science)!=returned.npos,"replay failed to report the collected result");
        require(returned.find(first_line)==returned.rfind(first_line),"replay duplicated science stderr");
        puts("PASS wrapper collected-cleanup");return;
    }
    if (mode=="orphan-invalid") {
        exited(0,true);
        for (int n:{1,2}) {
            auto name="knc_orphan-task-1-"+std::to_string(n);
            require(!std::filesystem::exists(std::filesystem::path("project")/name),"orphan still active");
            bool preserved=false;
            for (auto& e:std::filesystem::directory_iterator("project"))
                preserved |= e.path().filename().string().find(name)!=std::string::npos && !contents(e.path().string()).empty();
            require(preserved && trace(name.c_str()),"orphan evidence or notice missing");
        }
        require(!contents("result.data").empty() && contents("nbody_stderr.txt").find("search_likelihood")!=std::string::npos,
            "quarantined record blocked unrelated science output");
        require(trace("cannot verify owner") && trace("cannot match"),"missing distinct ownership diagnostics");
        require(contents(BOINC_FINISH_CALLED_FILE).find("\nnotice\n")!=std::string::npos,"missing BOINC orphan notice");
        puts("PASS wrapper orphan-invalid");return;
    }
    if (mode=="ledger-missing" || mode=="bad-config") {
        // Hold the graphics mapping through the temporary exit.
        HANDLE mapping=nullptr;
        void* address=nullptr;
        wait([&]{mapping=attach_shmem("boinc_knc_nbody_731",&address);return mapping!=nullptr;},
            "setup graphics mapping missing");
        wait(stopped,"persistent setup fault did not back off");
        exited(0,false);
        std::string key=mode=="ledger-missing"?"missing/jobs.jsonl":"poll_interval";
        auto marker=contents("boinc_temporary_exit");
        require(atoi(marker.c_str())>60,"setup fault used transport delay");
        require(trace(key.c_str()) && marker.find(key)!=std::string::npos,"setup diagnostic missing path/key");
        require(static_cast<knc_graphics*>(address)->status==KNC_SETUP_FAULT,"setup graphics status missing");
        detach_shmem(mapping,address);
        printf("PASS wrapper %s setup backoff, diagnostic and graphics\n",mode.c_str());
        return;
    }
    if (mode=="admission-quit" || mode=="ledger-timeout" || mode=="restart-start") {
        wait([&]{return !lease().empty() && !contents(lease()+"/progress").empty();},"initial science did not start");
        auto dir=lease();
        int pid=std::stoi(contents(dir+"/pid"));
        if(mode=="restart-start"){
            require(kill(pid,SIGKILL)==0 && !exists("knc_checkpoint"),"initial failure must precede host checkpoint");
            completed();
            require(trace("restart 1/3") && !trace("checkpoint uploaded"),"missing restart from beginning");
        } else {
            wait([&]{return !contents(dir+"/checkpoint").empty();},"no periodic checkpoint");
            require(shm->process_control_request.send_msg("<suspend/>"),"suspend for admission");
            wait([&]{return trace("signal STOP");},"missing STOP");
            struct Guard {int pid; ~Guard(){if(pid>0)kill(pid,SIGCONT);}} guard{pid};
            auto checkpoint=contents(dir+"/checkpoint");
            if(mode=="ledger-timeout") std::ofstream("jobs.jsonl",std::ios::app)<<"bad row\n";
            else std::ofstream("card/.dma-stop").close();
            require(shm->process_control_request.send_msg("<resume/>"),"resume for admission");
            wait([&]{return trace("awaiting admission");},"no admission wait");
            if(mode=="admission-quit"){
                // Readers can still see the latch, but the first turn-close append will fail.
                HANDLE ledger=CreateFileA("jobs.jsonl",GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
                require(ledger!=INVALID_HANDLE_VALUE,"hold ledger against append");
                require(shm->process_control_request.send_msg("<quit/>"),"quit during admission");
                wait([&]{return !std::filesystem::exists(dir);},"quit did not clean card");
                for(int n=0;n<15;++n){heartbeat();Sleep(100);}
                require(!stopped() && exists("knc_turn"),"quit did not retry turn close");
                CloseHandle(ledger);
            } else wait_notice(KNC_WAIT_LEDGER);
            wait(stopped,"admission failed to leave");
            exited(0,false);
            require(kill(pid,0)!=0 && !exists("knc_turn"),"admission left a process or open turn");
            guard.pid=0;
            cleaned();
            require(contents("knc_checkpoint")==checkpoint,"wrong saved checkpoint");
            if(mode=="ledger-timeout"){
                auto msg=contents("boinc_temporary_exit");
                require(atoi(msg.c_str())==3600 && msg.find("row 2")!=msg.npos && msg.find("notice")!=msg.npos,
                    "ledger timeout missing row and 3600 notice");
                auto rows=contents("jobs.jsonl");
                rows.erase(rows.find("bad row\n"),8);
                std::ofstream("jobs.jsonl")<<rows;
            } else require(!exists("boinc_temporary_exit"),"quit used temporary exit");
        }
        printf("PASS wrapper %s\n",scenario);return;
    }
    if (mode=="sibling-backoff" || mode=="killed-owner" || mode=="orphan-offline" || mode=="refused-cleanup") {
        namespace fs=std::filesystem;
        wait([&]{return !lease().empty() && !contents(lease()+"/progress").empty();},"initial science did not start");
        auto dir=lease();
        int pid=std::stoi(contents(dir+"/pid"));
        struct Guard {int pid; ~Guard(){if(pid>0) kill(pid,SIGKILL);}} guard{pid};
        auto record=fs::absolute("project")/("knc_orphan-"+fs::path(dir).filename().string());
        require(kill(pid,SIGSTOP)==0,"hold private fake app");
        if(mode=="sibling-backoff"){
            std::ofstream("card/.unreachable").close();
            exited(0,false);
            fs::remove("card/.unreachable");
            fs::create_directory("sibling");
            for(auto file:{"init_data.xml","knc_wrapper.cfg","params.lua","input.hist","histogram.txt","params.data","hist.data"})
                fs::copy_file(file,fs::path("sibling")/file);
            std::ofstream("sibling/knc_wrapper.cfg",std::ios::app)<<"booking_ledger="<<fs::absolute("jobs.jsonl").string()<<'\n';
            auto owner_turn=contents("knc_turn");
            owner_turn.resize(owner_turn.find_first_of("\r\n"));
            auto owner=fs::current_path();
            fs::current_path("sibling");
            restart_wrapper();
            wait([&]{return !lease().empty() && !contents(lease()+"/progress").empty();},"sibling did not start");
            require(kill(pid,0)==0 && fs::exists(record) && contents((owner/"knc_remote").string())==dir+"\n",
                "sibling touched backed-off lease");
            auto ledger=contents((owner/"jobs.jsonl").string());
            require(!owner_turn.empty() && ledger.find(owner_turn)==ledger.rfind(owner_turn),"sibling closed owner turn");
            require(shm->process_control_request.send_msg("<abort/>"),"stop sibling");
            exited(202,true);
            fs::current_path(owner);
            restart_wrapper();
            completed();
        } else {
            crash_wrapper();
            if(mode=="orphan-offline"){
                auto turn=contents("knc_turn");
                turn.resize(turn.find_first_of("\r\n"));
                fs::remove("knc_remote");
                fs::remove("knc_turn");
                std::ofstream("card/.unreachable").close();
                for(int start=0;start<4;++start){
                    fs::remove("boinc_temporary_exit");
                    restart_wrapper();
                    exited(0,false);
                    require(atoi(contents("boinc_temporary_exit").c_str())==60,"orphan scan missed transport backoff");
                    auto data=contents(record.string());
                    require(data.size()>=2 && data.substr(data.size()-2)=="0\n",
                        "offline orphan spent a cleanup refusal or lost its record");
                    require(lease().empty() && kill(pid,0)==0,"offline scanner staged work or lost orphan");
                }
                fs::remove("card/.unreachable");
                restart_wrapper();
                completed();
                require(kill(pid,0)!=0 && !fs::exists(record),"reachable orphan was not cleaned");
                std::istringstream rows(contents("jobs.jsonl"));
                std::string row;
                int finishes=0;
                while(std::getline(rows,row)){
                    if(row.find(turn)!=row.npos && row.find("\"event\":\"finish\"")!=row.npos) ++finishes;
                }
                require(finishes==1,"orphan turn must close exactly once");
            } else if(mode=="killed-owner"){
                fs::remove("knc_remote"); fs::remove("knc_turn");
                std::ofstream("card/.dma-stop").close();
                restart_wrapper();
                wait([&]{return trace("awaiting admission");},"cleanup did not wait for admission");
                require(kill(pid,0)==0,"orphan cleanup before admission");
                fs::remove("card/.dma-stop");
                completed();
                require(kill(pid,0)!=0 && !fs::exists(record),"killed wrapper leaked process or record");
            } else {
                require(kill(pid,SIGKILL)==0,"stop private fixture");
                until([&]{return !contents(dir+"/exit").empty();},"supervisor did not publish exit");
                require(fs::remove(dir+"/exit"),"fixture supervisor still running");
                std::ofstream(dir+"/pid")<<"unreadable\n";
                for(int tries=1;tries<=3;++tries){
                    // The same owner retries, then BOINC recycles its slot.
                    if(tries==3){fs::remove("knc_remote");fs::remove("knc_turn");}
                    restart_wrapper();
                    if(tries<3){
                        exited(0,false);
                        std::istringstream fields(contents(record.string()));
                        std::string field,last;
                        while(std::getline(fields,field)) last=field;
                        require(last==std::to_string(tries) && lease()==dir,"own cleanup count or lease lost");
                    } else {
                        exited(0,true);
                        require(!contents("result.data").empty() && !fs::exists(record),"refused cleanup blocked science");
                    }
                }
                bool aside=false;
                for(auto& e:fs::directory_iterator("project"))
                    aside |= e.path().string().find(record.filename().string()+".aside-")!=std::string::npos;
                require(aside && contents(BOINC_FINISH_CALLED_FILE).find("notice")!=std::string::npos,
                    "no third refusal evidence or notice");
            }
        }
        guard.pid=0;
        printf("PASS wrapper %s\n",scenario);return;
    }
    if (mode=="periodic-lost" || mode=="directory-lost" || mode=="app-killed" || mode=="restart-limit" || mode=="abort-offline" ||
        mode=="backoff-orphan" || mode=="abort-same" || mode=="midrun-latch" || mode=="suspended-restart" ||
        mode=="quit-dead" || mode=="quit-no-pid") {
        auto running=[&] {
            wait([&]{auto dir=lease();return !dir.empty() && !contents(dir+"/progress").empty();},
                "card simulation did not start");
        };
        if (mode=="periodic-lost") {
            wait([&]{
                char msg[MSG_CHANNEL_SIZE];
                if (!shm->app_status.get_msg(msg)) return false;
                auto stamp=strstr(msg,"<checkpoint_cpu_time>");
                return stamp && atof(stamp+21)>0 && exists("knc_checkpoint");
            },"no periodic host checkpoint reported to BOINC");
        }
        running();
        auto dir=lease();
        auto pid=std::stoi(contents(dir+"/pid"));
        if (mode=="midrun-latch" || mode=="suspended-restart") {
            struct Unfreeze {
                int pid;
                ~Unfreeze(){if(pid>0) kill(pid,SIGCONT);}
            } unfreeze{pid};
            require(shm->process_control_request.send_msg("<suspend/>"),"suspend app");
            wait([&]{return trace("signal STOP");},"app did not stop");
            std::ofstream("card/.dma-stop").close();
            if (mode=="suspended-restart") {
                wait([&]{return trace("long suspension");},"suspend retained booking");
                std::ofstream(dir+"/old-attempt").close();
                require(kill(pid,SIGKILL)==0,"kill suspended app");
                wait([&]{return !contents(dir+"/exit").empty();},"suspended app death not published");
                require(std::filesystem::exists(dir+"/old-attempt") && !exists("knc_restarts"),"restart work while suspended");
            } else {
                std::ofstream("jobs.jsonl",std::ios::app)<<"{";
            }
            require(shm->process_control_request.send_msg("<resume/>"),"resume app");
            if (mode=="midrun-latch") {
                wait([&]{return trace("incomplete ledger JSON");},"resume did not observe incomplete ledger");
                std::ofstream("jobs.jsonl",std::ios::app)<<R"("jobId":"other","event":"end"})"<<std::endl;
            }
            wait_notice(KNC_WAIT_LATCH);
            require(!stopped() && !trace("signal CONT"),"mid-run admission exited or resumed behind latch");
            if(mode=="suspended-restart") require(std::filesystem::exists(dir+"/old-attempt"),"restart wiped before admission");
            std::filesystem::remove("card/.dma-stop");
            completed();
            unfreeze.pid=0;
        } else if (mode=="quit-dead" || mode=="quit-no-pid") {
            if(mode=="quit-dead") {
                require(kill(pid,SIGKILL)==0,"kill before quit");
                wait([&]{return !contents(dir+"/exit").empty();},"death not published");
            } else {
                std::filesystem::rename(dir+"/pid",dir+"/pending-pid");
            }
            require(shm->process_control_request.send_msg("<quit/>"),"send race quit");
            if(mode=="quit-no-pid") {
                for (int i=0;i<20;++i){heartbeat();Sleep(100);}
                if(std::filesystem::exists(dir+"/pending-pid")) std::filesystem::rename(dir+"/pending-pid",dir+"/pid");
            }
            exited(0,false);
            require(!exists("knc_turn") && kill(pid,0)!=0,"quit left running app or open turn");
        } else if (mode=="abort-offline" || mode=="backoff-orphan" || mode=="abort-same") {
            auto offline=std::filesystem::path(getenv("KNC_FAKE_CARD"))/".unreachable";
            struct ResumeOnFailure {
                int pid;
                ~ResumeOnFailure() {if (pid>0) kill(pid,SIGCONT);}
            } paused{pid};
            require(kill(pid,SIGSTOP)==0,"freeze fake process until orphan cleanup");
            std::ofstream(offline).close();
            if (mode=="backoff-orphan") exited(0,false);
            else {
                require(shm->process_control_request.send_msg("<abort/>"),"send offline abort");
                exited(202,true);
            }
            require(lease()==dir,"offline exit lost lease");
            // BOINC can recycle the slot before another task runs.
            require(kill(pid,0)==0,"offline abort had no orphan to clean");
            require(std::filesystem::is_regular_file(std::filesystem::path("project")/
                ("knc_orphan-"+std::filesystem::path(dir).filename().string())), "missing project orphan record");
            if (mode!="abort-same") {
                std::filesystem::remove("knc_remote");
                std::filesystem::remove("knc_turn");
            }
            std::filesystem::remove(BOINC_FINISH_CALLED_FILE);
            std::filesystem::remove(offline);
            restart_wrapper();
            if (mode=="abort-same") { exited(202,true);cleaned(); } else completed();
            require(kill(pid,0)!=0 && trace(mode=="abort-same"?"same-slot abort cleanup":"orphan cleaned"),"next wrapper did not clean orphan");
            paused.pid=0;
        } else if (mode=="periodic-lost" || mode=="directory-lost" || mode=="app-killed") {
            if (mode!="periodic-lost") {
                require(shm->process_control_request.send_msg("<quit/>"),"send quit for host checkpoint");
                exited(0,false);
                require(!contents("knc_checkpoint").empty(),"host checkpoint missing");
                restart_wrapper();
                running();
                dir=lease();
                pid=std::stoi(contents(dir+"/pid"));
            }
            if (mode=="app-killed") {
                // Reproduce loss of both the app and the supervisor's exit file.
                auto parent=std::stoi(contents("/proc/"+std::to_string(pid)+"/ppid"));
                require(parent>1 && std::filesystem::equivalent("/proc/"+std::to_string(parent)+"/cwd",dir),
                    "expected supervisor in private fake directory");
                require(kill(parent,SIGKILL)==0,"kill private supervisor");
                require(kill(pid,SIGKILL)==0,"kill checkpointed app");
                completed();
                require(trace("restart 1/3"),"missing checkpoint restart");
            } else {
                std::ofstream("card/.unreachable").close();
                exited(0,false);
                require(atoi(contents("boinc_temporary_exit").c_str())==60,"expected transport backoff");
                std::filesystem::remove("card/.unreachable");
                require(kill(pid,SIGKILL)==0,"release Windows executable mapping");
                until([&]{return !contents(dir+"/exit").empty();},"supervisor did not publish exit");
                auto target=std::filesystem::canonical(dir);
                require(target.parent_path()==std::filesystem::canonical("card") &&
                    target.filename().string().rfind("task-",0)==0,"expected private fake card directory");
                std::filesystem::remove_all(target);
                // Windows pins loaded executables. Model Linux's /proc/PID/cwd
                // link for a survivor using a real idle process with that cwd.
                auto deleted=dir+" (deleted)";
                std::filesystem::create_directory(deleted);
                pid_t survivor=fork();
                if (!survivor) {
                    if (chdir(deleted.c_str())) _exit(1);
                    for (;;) pause();
                }
                require(survivor>0,"create deleted-cwd survivor");
                struct Reap {
                    pid_t pid;
                    ~Reap(){if (pid>0){kill(pid,SIGKILL);waitpid(pid,nullptr,0);}}
                } reap{survivor};
                until([&]{return std::filesystem::read_symlink("/proc/"+std::to_string(survivor)+"/cwd")==deleted;},"survivor cwd missing");
                restart_wrapper();
                wait([&]{return !contents(dir+"/pid").empty();},"lost directory did not relaunch");
                int status=0;
                require(waitpid(survivor,&status,WNOHANG)==survivor && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL,
                    "old lease process survived directory recovery");
                reap.pid=0;
                std::filesystem::remove(deleted);
                completed();
            }
            require(contents("nbody_stdout.txt").find("Resumed from checkpoint")!=std::string::npos,
                "restaged app ignored host checkpoint");
        } else {
            require(kill(pid,SIGKILL)==0,"kill fake card app");
            wait([&]{
                auto dir=lease();
                auto published=contents(dir+"/pid");
                return trace("restart 1/1") && !published.empty() && std::stoi(published)!=pid &&
                    !contents(dir+"/progress").empty();},
                "expected one app restart");
            // The remaining budget belongs to the BOINC task, including
            // after a host wrapper disappears and reattaches to its lease.
            crash_wrapper();
            restart_wrapper();
            wait([&]{return trace("signal CONT");},"failed to resume reattached app");
            require(kill(std::stoi(contents(lease()+"/pid")),SIGKILL)==0,"kill restarted app");
            wait(stopped,"restart limit did not end task");
            DWORD code=0;
            require(GetExitCodeProcess(pi.hProcess,&code) && code && exists(BOINC_FINISH_CALLED_FILE),
                "restart exhaustion must finish with error");
            cleaned();
        }
        printf("PASS wrapper %s\n",mode.c_str());return;
    }
    if (mode=="progress-split") {
        // Setup is about 20% of this fixture: the bar must not jump to 75% when setup ends, and must not
        // go backwards when the wrapper restarts mid-run.
        double latest=0,during_start=0,peak=0;
        auto drain=[&] {
            char msg[MSG_CHANNEL_SIZE];
            while (shm->app_status.get_msg(msg)) {auto p=strstr(msg,"<fraction_done>");if (p) latest=atof(p+15);}
        };
        auto progress=[&] {auto t=contents(lease()+"/progress");return t.empty()?-1.0:atof(t.c_str());};
        wait([&]{drain();return !lease().empty() && progress()>=0;},"steps did not start");
        wait([&]{drain();if (progress()==0) during_start=std::max(during_start,latest);return progress()>=.25 && latest>0;},"step progress missing");
        require(during_start<.5,"fraction right after setup is far above the setup share");
        require(latest<.6,"fraction at 25% of steps ignores the long step phase");
        peak=latest;
        crash_wrapper();restart_wrapper();
        wait([&]{drain();return latest>0;},"no fraction after restart");
        require(latest>=peak-1e-9,"fraction went backwards across a wrapper restart");
        while (!stopped()) {heartbeat();drain();if (latest>0) require(latest>=peak-1e-9,"fraction went backwards after restart");peak=std::max(peak,latest);Sleep(100);}
        completed();
        require(peak>.9,"fraction never approached completion");
        puts("PASS wrapper progress-split: setup share follows the run, monotonic across restart");return;
    }
    if (s11_scenario(mode,shm,pi,heartbeat,wait,stopped,exited,trace,cleaned)) return;
    if (mode=="cleanup-status") {
        exited(0,false);
        auto reason=contents("boinc_temporary_exit");
        require(reason.find("exit 2")!=reason.npos && reason.find("fixture cleanup error")!=reason.npos &&
            !trace("card unreachable"),"reachable cleanup error lost its status or reason");
        puts("PASS wrapper cleanup-status"); return;
    }
    if (mode=="hostkey-refused") {
        // S13-08: a refused card host key is a setup fault: one attempt, the one-hour
        // setup backoff and a specific reason, never a computation error or retry loop.
        // tests/hostkey.sh checks which of the two reasons applies.
        exited(0,false);
        auto reason=contents("boinc_temporary_exit");
        const char* link="see docs/card-host-key.md";
        require(atoi(reason.c_str())==3600 && reason.find(link)!=reason.npos,"host-key refusal lacks setup backoff or reason");
        require(trace(link),"host-key diagnostic missing from knc_wrapper.log");
        require(!trace("failed (attempt") && !trace("exhausted retry_limit"),"host-key refusal was retried");
        puts("PASS wrapper hostkey-refused"); return;
    }
    auto remote_started=[&] {
        wait([&]{auto dir=contents("knc_remote");while(!dir.empty()&&(dir.back()==10||dir.back()==13))dir.pop_back();
            return !dir.empty() && !contents(dir+"/progress").empty();},"simulation did not start");
    };
    if (mode=="hostkey-quit") {
        // Quit with the trusted key: the slot keeps a host checkpoint for the next start.
        remote_started();
        require(shm->process_control_request.send_msg("<quit/>"),"send quit");
        exited(0,false); cleaned();
        require(!contents("knc_checkpoint").empty() && trace("checkpoint saved"),"quit lost checkpoint");
        puts("PASS wrapper hostkey-quit"); return;
    }
    if (mode=="hostkey-abort") {
        // The card changes key while the task runs; abort cleanup cannot reach it.
        remote_started();
        std::filesystem::rename("card-key.next","card-key");
        require(shm->process_control_request.send_msg("<abort/>"),"send abort");
        exited(202,true);
        require(trace("abort recorded orphan") && trace("card host key does not match"),"abort lost its orphan record or reason");
        puts("PASS wrapper hostkey-abort"); return;
    }
    if (mode=="hostkey-ok") {completed(); puts("PASS wrapper hostkey-ok outputs"); return;}
    if (mode=="unreachable" || mode=="scp-options") {
        // BOINC temporary_exit writes this file and deliberately omits finish.
        exited(0,false);
        require(exists("boinc_temporary_exit"),"temporary exit marker missing");
        require(trace(mode=="scp-options"?"exhausted retry_limit=0":"exhausted retry_limit=2"),"bounded retry diagnostic missing");
        puts("PASS wrapper unreachable"); return;
    }
    if (mode=="real") {
        // Real tasks return only BOINC stderr, with no result.data declaration.
        bool done=false;
        auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(7200);
        while (std::chrono::steady_clock::now()<deadline) {
            heartbeat();
            if (stopped()) {done=true;break;}
            Sleep(100);
        }
        if (!done) {
            std::string remote=contents("knc_remote");
            while (!remote.empty() && (remote.back()=='\n' || remote.back()=='\r')) remote.pop_back();
            for (const char* name:{"stderr.txt","stdout.txt","progress"}) {
                std::ofstream saved(std::string("timeout-")+name,std::ios::binary);
                saved<<contents(remote+"/"+name);
            }
            require(shm->process_control_request.send_msg("<abort/>"),"send bounded real-run abort");
            wait(stopped,"real-run abort timeout");
            throw std::runtime_error("real 117676 exceeded two hours; fake-card app aborted");
        }
        exited(0,true); cleaned();
        require(contents("nbody_stderr.txt").find("search_likelihood")!=std::string::npos,"real N-body likelihood missing");
        puts("PASS wrapper real 117676 completed; no declared output files"); return;
    }
    if (mode=="graphics-launch") {
        struct GraphicsProcesses {
            PROCESS_INFORMATION views[2]={};
            ~GraphicsProcesses(){for(auto& v:views)if(v.hProcess){
                if(WaitForSingleObject(v.hProcess,0)==WAIT_TIMEOUT)TerminateProcess(v.hProcess,99);
                WaitForSingleObject(v.hProcess,5000);CloseHandle(v.hThread);CloseHandle(v.hProcess);
            }}
        } children;
        auto& views=children.views; HWND windows[2]={};
        STARTUPINFOA si={};si.cb=sizeof(si);
        for(int i=0;i<2;i++) {
            // Same executable, arguments and slot cwd as BOINC; screenshot
            // is the only extra argument, for framebuffer evidence.
            std::string cmd=std::string("\"")+getenv("KNC_GRAPHICS_EXE")+"\""+
                (i?" --fullscreen":"")+" --screenshot "+(i?"screensaver.bmp":"manager.bmp");
            require(CreateProcessA(nullptr,cmd.data(),nullptr,nullptr,FALSE,0,nullptr,nullptr,&si,&views[i]),"BOINC-style graphics launch");
            wait([&]{
                struct Search {DWORD pid;HWND result;};
                Search search={views[i].dwProcessId,nullptr};
                EnumWindows([](HWND w,LPARAM p)->BOOL {
                    auto* s=reinterpret_cast<Search*>(p);DWORD pid=0;GetWindowThreadProcessId(w,&pid);
                    char cls[64]={};GetClassNameA(w,cls,sizeof(cls));
                    if(pid==s->pid && !strcmp(cls,"BOINC_app"))s->result=w;
                    return TRUE;
                },reinterpret_cast<LPARAM>(&search));
                windows[i]=search.result;return windows[i]!=nullptr;
            },"BOINC screensaver window class missing");
            LONG style=GetWindowLongA(windows[i],GWL_STYLE);
            require(i?!(style&WS_CAPTION):bool(style&WS_CAPTION),"graphics window mode");
            if(i) {
                RECT rect;GetWindowRect(windows[i],&rect);
                require(rect.left==0 && rect.top==0 && rect.right==GetSystemMetrics(SM_CXSCREEN) &&
                    rect.bottom==GetSystemMetrics(SM_CYSCREEN),"fullscreen dimensions");
            }
            wait([&]{char title[256]={};GetWindowTextA(windows[i],title,sizeof(title));
                return strstr(title,"running") && exists(i?"screensaver.bmp":"manager.bmp");
            },"live graphics screenshot missing");
        }
        CloseWindow(windows[1]); // Windows screensaver shutdown request
        require(WaitForSingleObject(views[1].hProcess,120000)==WAIT_OBJECT_0,"screensaver graceful shutdown");
        require(!stopped(),"screensaver stop ended science");
        completed();
        require(WaitForSingleObject(views[0].hProcess,120000)==WAIT_OBJECT_0,"Manager graphics stayed open after task end");
        for(auto& view:views){DWORD code=99;require(GetExitCodeProcess(view.hProcess,&code)&&code==0,"graphics exit status");CloseHandle(view.hThread);CloseHandle(view.hProcess);view={};}
        puts("PASS graphics-launch: Manager window, screensaver fullscreen, live snapshots/captures, saver stop preserves science, task-end exit");
        return;
    }
    double fraction=0;
    wait([&] {
        char msg[MSG_CHANNEL_SIZE];
        if (shm->app_status.get_msg(msg)) {
            auto p=strstr(msg,"<fraction_done>"); if (p) fraction=atof(p+15);
        }
        return fraction>0 && fraction<1;
    },"wrapper did not report running progress");
    if (mode=="graphics") {
        void* address=nullptr; HANDLE mapping=nullptr;
        wait([&]{mapping=attach_shmem("boinc_knc_nbody_731",&address);return mapping!=nullptr;},"graphics mapping missing");
        auto* shared=static_cast<knc_graphics*>(address);
        knc_graphics copy={};
        auto sample=[&]{
            uint32_t before=*(volatile uint32_t*)&shared->sequence; MemoryBarrier();
            memcpy(&copy,shared,sizeof(copy)); MemoryBarrier();
            return !(before&1) && before==*(volatile uint32_t*)&shared->sequence &&
                copy.magic==KNC_GRAPHICS_MAGIC && copy.size==sizeof(copy);
        };
        wait([&]{return sample() && copy.snapshot.body_count>0 && copy.status==KNC_RUNNING;},"no live snapshot");
        uint32_t first=copy.sequence;
        // Launch the real graphics consumer in the same BOINC slot.
        PROCESS_INFORMATION gfx={}; STARTUPINFOA si={};si.cb=sizeof(si);
        std::string cmd=std::string("\"")+getenv("KNC_GRAPHICS_EXE")+"\"";
        require(CreateProcessA(nullptr,cmd.data(),nullptr,nullptr,FALSE,CREATE_NO_WINDOW,nullptr,nullptr,&si,&gfx),"live graphics launch");
        require(shm->process_control_request.send_msg("<suspend/>"),"send suspend");
        wait([&]{return sample() && copy.status==KNC_SUSPENDED;},"graphics did not suspend");
        uint32_t paused=copy.sequence;
        wait([&]{return sample() && copy.sequence!=paused;},"suspended heartbeat stalled");
        std::string dir=contents("knc_remote");while(!dir.empty() && (dir.back()==10||dir.back()==13))dir.pop_back();
        wait([&]{auto file=contents(dir+"/snapshot");return sample() && file.size()==sizeof(knc_snapshot) &&
            !memcmp(file.data(),&copy.snapshot,sizeof(knc_snapshot));},"snapshot differs from x86 file");
        // The real reader must show suspension and then live running state.
        HWND gw=nullptr;
        wait([&]{gw=FindWindowA("BOINC_app","MilkyWay@home - suspended");return gw!=nullptr;},"live graphics suspended title");
        uint64_t step=copy.snapshot.step;
        require(shm->process_control_request.send_msg("<resume/>"),"send resume");
        wait([&]{return sample() && copy.status==KNC_RUNNING && copy.sequence!=first && copy.snapshot.step>step;},"snapshot did not resume");
        wait([&]{return FindWindowA("BOINC_app","MilkyWay@home - running")!=nullptr;},"live graphics running title");
        completed();
        require(sample() && copy.status==KNC_FINISHED,"graphics did not finish");
        PostMessageA(gw,WM_CLOSE,0,0);require(WaitForSingleObject(gfx.hProcess,120000)==WAIT_OBJECT_0,"graphics exit");
        CloseHandle(gfx.hThread);CloseHandle(gfx.hProcess);detach_shmem(mapping,address);
        puts("PASS graphics relay: x86 bytes, sequence, suspended heartbeat, resume, finished, live window");return;
    }
    if (mode=="suspend" || mode=="quit" || mode=="abort") {
        wait([&]{auto dir=contents("knc_remote");while(!dir.empty()&&(dir.back()==10||dir.back()==13))dir.pop_back();
            return !dir.empty() && !contents(dir+"/progress").empty();},"simulation did not start");
    }
    if (mode=="normal") {completed(); puts("PASS wrapper normal outputs"); return;}
    if (mode=="abort") {
        require(shm->process_control_request.send_msg("<abort/>"),"send abort");
        exited(202,true); cleaned(); require(trace("signal KILL"),"abort did not kill card");
        require(!exists("result.data"),"abort produced output"); puts("PASS wrapper abort"); return;
    }
    if (mode=="suspend") {
        require(shm->process_control_request.send_msg("<suspend/>"),"send suspend");
        wait([&]{return trace("signal STOP");},"card did not suspend");
        std::string dir=contents("knc_remote"); while (!dir.empty() && (dir.back()=='\n' || dir.back()=='\r')) dir.pop_back();
        // The file is independent of BOINC's suppression of suspended status.
        auto before=contents(dir+"/progress"); require(!before.empty(),"no remote progress file");
        for (int i=0;i<25;++i) {heartbeat(); Sleep(100); require(contents(dir+"/progress")==before,"card advanced while stopped");}
        require(shm->process_control_request.send_msg("<resume/>"),"send resume");
        wait([&]{return trace("signal CONT") && contents(dir+"/progress")!=before;},"card did not resume");
        completed(); puts("PASS wrapper suspend/resume"); return;
    }
    require(mode=="quit","unknown wrapper scenario");
    require(shm->process_control_request.send_msg("<quit/>"),"send quit");
    exited(0,false); cleaned();
    require(!contents("knc_checkpoint").empty() && trace("checkpoint saved"),"quit lost checkpoint");
    restart_wrapper();
    completed();
    require(trace("checkpoint uploaded for restart"),"restart omitted checkpoint");
    require(contents("nbody_stdout.txt").find("Resumed from checkpoint")!=std::string::npos,"N-body checkpoint restore diagnostic missing");
    puts("PASS wrapper quit/checkpoint/restart");
}
