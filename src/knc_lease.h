// Project records survive both a killed wrapper and BOINC recycling its slot.
static std::string cleanup_notice;
static int finish_with_notice(int status) {
    return cleanup_notice.empty()?boinc_finish(status):boinc_finish_message(status,cleanup_notice.c_str(),true);
}
static void set_aside(const fs::path& path,const fs::path& original,const std::string& why) {
    auto dest=original;
    dest+=".aside-"+std::to_string(std::chrono::system_clock::now().time_since_epoch().count());
    std::error_code ec;
    fs::rename(path,dest,ec);
    cleanup_notice=ec ? "Cannot set aside "+path.string()+": "+ec.message()+"; "+why :
        "Lease record set aside at "+dest.string()+": "+why;
    log(cleanup_notice);
}

struct CleanupDeferred:std::runtime_error {using std::runtime_error::runtime_error;};

struct LeaseRecord {
    fs::path path,slot;
    std::string dir,account,id,ledger,phase="active";
    unsigned failures=0;

    void save() const {
        auto data=dir+"\n"+account+"\n"+id+"\n"+ledger+"\n"+slot.string()+"\n"+
            phase+"\n"+std::to_string(failures)+"\n";
        replace_file(path,data);
    }
    void load() {
        std::ifstream in(path);
        std::string owner,count,extra;
        if (!(std::getline(in,dir) && std::getline(in,account) && std::getline(in,id) &&
              std::getline(in,ledger))) throw UnsafeCleanup("incomplete lease record");
        std::getline(in,owner);
        slot=owner;
        if (!slot.is_absolute()) throw UnsafeCleanup("cannot verify owner of legacy lease record");
        if (!std::getline(in,phase) || (phase!="active" && phase!="cleanup" && phase!="close") ||
            !std::getline(in,count) || count.size()!=1 || count[0]<'0' || count[0]>'3' || std::getline(in,extra))
            throw UnsafeCleanup("invalid lease cleanup state");
        failures=count[0]-'0';
    }
    void clean(const Card& card,const fs::path& original) {
        if(phase=="close") return;
        phase="cleanup";
        save();
        std::string refusal="three cleanup attempts already recorded";
        if(failures<3){
            try {card.kill_and_clean(dir);refusal.clear();}
            catch(const UnsafeCleanup& e){refusal=e.what();}
            if(refusal.empty()){
                phase="close";
                save();
                return;
            }
            ++failures;
            save();
        }
        log("cleanup attempt "+std::to_string(failures)+" for "+dir+": "+refusal);
        if(failures==3) set_aside(path,original,refusal);
        throw CleanupDeferred(refusal);
    }
    bool held() const {
        // Only definite absence or a different complete lease proves abandonment.
        auto lease=slot/"knc_remote";
        std::error_code ec;
        if (!fs::exists(lease,ec)) return bool(ec);
        std::ifstream in(lease);
        std::string value;
        return !std::getline(in,value) || trim(value)==dir;
    }
    void validate(const Config& c,const Card& card,const fs::path& original) const {
        card.validate(dir);
        if (original.filename()!="knc_orphan-"+fs::path(dir).filename().string() ||
            account!=c.user+"@"+c.host || ledger!=c.ledger.string() ||
            (!id.empty() && (!c.booking || !Turn::valid_id(id))))
            throw UnsafeCleanup("cannot match lease record to card/booking_ledger");
    }
};

// A failed append leaves the turn ID in the project record for the next start.
template<class F> static bool close_with_retry(F close_turn) {
    auto deadline=Clock::now()+std::chrono::seconds(30);
    for(;;) {
        try {close_turn();return true;}
        catch(const SetupFault& e){if(Clock::now()>=deadline){log(e.what());return false;}}
        catch(const AdmissionWait& e){if(Clock::now()>=deadline){log(e.what());return false;}}
        if(graphics_tick) graphics_tick();
        boinc_sleep(1);
    }
}

class Lease {
    Card& card;
    Turn& turn;
public:
    LeaseRecord record;
    bool owned=false;
    Lease(const Config& c,Card& remote,Turn& booking):card(remote),turn(booking) {
        record.dir=card.dir;
        record.slot=fs::canonical(".");
        record.account=c.user+"@"+c.host;
        record.ledger=c.ledger.string();
        record.path=orphan_store(c)/("knc_orphan-"+fs::path(card.dir).filename().string());
        record.id=turn.saved_id();
        owned=fs::exists("knc_remote");
        if(owned){
            if(fs::exists(record.path)){
                try {
                    LeaseRecord saved;
                    saved.path=record.path;
                    saved.load();
                    saved.validate(c,card,saved.path);
                    if(saved.slot!=record.slot || saved.dir!=card.dir) throw UnsafeCleanup("owner slot mismatch");
                    record=saved;
                    turn.restore(record.id);
                } catch(const UnsafeCleanup& e) {
                    // A matching local lease can adopt an old-format record.
                    std::istringstream old(read(record.path));
                    std::string dir,user,id,ledger,action;
                    std::getline(old,dir);std::getline(old,user);std::getline(old,id);std::getline(old,ledger);
                    std::getline(old,action);
                    if(dir!=record.dir || user!=record.account || ledger!=record.ledger ||
                       !(action.empty() || action=="abort" || action=="retry")) throw SetupFault(e.what());
                    if(action!="retry") replace_file("knc_aborted",dir+"\n");
                }
            }
            sync();
        }
        turn.changed=[this]{if(owned)sync();};
    }
    ~Lease(){turn.changed={};}
    void sync(){record.id=turn.saved_id();record.save();}
    void create() {
        // Publish the slot first. A sibling may inspect the project record as
        // soon as it appears. No card process can start before both writes.
        replace_file("knc_remote",card.dir+"\n");owned=true;sync();
    }
    void clean() {
        try {record.clean(card,record.path);}
        catch(const CleanupDeferred&){
            if(record.failures==3){
                // The quarantined record now holds the uncertain turn ID.
                owned=false;
                fs::remove("knc_remote");
                turn.detach();
            }
            throw;
        }
    }
    bool finish_turn(const char* reason) {
        if(close_with_retry([&]{turn.finish(reason);})) return true;
        if(!owned) record.phase="close";
        sync();
        if(!owned) turn.detach();
        return false;
    }
    bool release(const char* reason) {
        record.phase="close";sync();
        bool closed=finish_turn(reason);
        if(closed) fs::remove(record.path);
        // If append still failed, the close-only record owns reconciliation.
        else turn.detach();
        owned=false;
        fs::remove("knc_remote");
        log("remote cleaned");
        return closed;
    }
};

// Admission precedes this scan. One nonblocking project lock also lets the
// next scanner recover rename claims left behind by a killed cleaner.
static void clean_orphans(const Config& c,const Card& card,Turn& turn,const std::function<void()>& admission) {
    const auto store=orphan_store(c);
    struct Lock {
        int fd;
        ~Lock(){if(fd>=0)close(fd);}
    } lock{open((store/".knc-clean.lock").c_str(),O_CREAT|O_RDWR|O_CLOEXEC,0600)};
    if(lock.fd<0 || flock(lock.fd,LOCK_EX|LOCK_NB)) {
        if(lock.fd<0 || errno!=EWOULDBLOCK) log("cannot lock lease records in "+store.string());
        return;
    }
    std::vector<fs::path> records;
    try {
        for(auto& e:fs::directory_iterator(store)){
            auto p=e.path();
            if(p.filename().string().rfind("knc_orphan-task-",0)==0 &&
               (!p.has_extension() || p.extension()==".claim")) records.push_back(p);
        }
    } catch(const fs::filesystem_error& e){log(e.what());return;}
    for(auto path:records){
        auto original=path;
        if(original.extension()==".claim") original.replace_extension();
        LeaseRecord r;
        r.path=path;
        try {
            std::string refusal;
            try {r.load();} catch(const UnsafeCleanup& e){refusal=e.what();}
            if(r.slot.is_absolute() && r.held()) continue;
            auto claimed=original;claimed+=".claim";
            if(path!=claimed) fs::rename(path,claimed);
            r.path=claimed;
            if(!refusal.empty()){set_aside(claimed,original,refusal);continue;}
            // Re-read after the atomic claim. An owner may have released a
            // previous generation while the scanner was enumerating files.
            try {r.load();}
            catch(const UnsafeCleanup& e){set_aside(claimed,original,e.what());continue;}
            if(r.held()){fs::rename(claimed,original);continue;}
            try {r.validate(c,card,original);}
            catch(const UnsafeCleanup& e){set_aside(claimed,original,e.what());continue;}
            if(r.phase!="close"){
                try {
                    admission();
                    r.clean(card,original);
                } catch(const Unreachable&){
                    fs::rename(claimed,original);
                    throw;
                } catch(const CleanupDeferred&){
                    if(r.failures<3) fs::rename(claimed,original);
                    continue;
                }
            }
            if(close_with_retry([&]{turn.close_orphan(r.id);})){
                fs::remove(claimed);
                log("orphan cleaned: "+r.dir);
            } else fs::rename(claimed,original);
        } catch(const fs::filesystem_error& e){log("lease scan: "+std::string(e.what()));}
    }
}
