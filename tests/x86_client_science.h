// S13-15: the x86 BOINC science app (milkyway_nbody built with BOINC_APP=1) under the fake client.
// The slot holds BOINC soft-link files for the logical inputs; the command line is the workunit's followed by the
// app version's "--nthreads N", as client/app_start.cpp builds it. Steps: suspend during star setup (process CPU
// time stops), resume (it grows again), the first progress and checkpoint report in the step loop, quit there
// (exit 0, no boinc_finish, checkpoint kept), relaunch (resumes from the checkpoint) and completion (exit 0,
// boinc_finish_called). The likelihoods in the slot's stderr.txt are checked by scripts/s13-15-x86.py.
#include <chrono>
static double process_cpu_seconds(HANDLE process) {
    FILETIME created, exited, kernel, user;
    require(GetProcessTimes(process, &created, &exited, &kernel, &user), "GetProcessTimes");
    auto seconds=[](FILETIME t){return (double)(((unsigned long long)t.dwHighDateTime<<32)|t.dwLowDateTime)*1e-7;};
    return seconds(kernel)+seconds(user);
}
static void science_launch(const char* command, PROCESS_INFORMATION& pi, const char* out) {
    SECURITY_ATTRIBUTES sa={sizeof(sa), nullptr, TRUE};
    HANDLE log=CreateFileA(out, GENERIC_WRITE, FILE_SHARE_READ, &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    require(log!=INVALID_HANDLE_VALUE, "stdout log");
    STARTUPINFOA si={}; si.cb=sizeof(si); si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdOutput=log; si.hStdError=log; si.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    std::string line=command;
    require(CreateProcessA(nullptr, line.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi),
            "CreateProcess");
    CloseHandle(pi.hThread); CloseHandle(log);
}
static void science_scenario(SHARED_MEM* shm, APP_CLIENT_SHM& ipc, const char* command) {
    using Clock=std::chrono::steady_clock;
    PROCESS_INFORMATION pi={};
    double fraction=0, checkpoint=0;
    auto pump=[&] {
        if (!shm->heartbeat.has_msg()) shm->heartbeat.send_msg(
            "<heartbeat><working_set_size>0</working_set_size><max_working_set_size>0</max_working_set_size></heartbeat>");
        char msg[MSG_CHANNEL_SIZE];
        if (shm->app_status.get_msg(msg)) {
            const char* p=strstr(msg, "<fraction_done>");
            if (p) fraction=atof(p+15);
            p=strstr(msg, "<checkpoint_cpu_time>");
            if (p) checkpoint=atof(p+21);
        }
    };
    auto running=[&]{return WaitForSingleObject(pi.hProcess,0)==WAIT_TIMEOUT;};
    auto wait=[&](auto predicate, const char* reason, double timeout, bool alive) {
        auto since=Clock::now();
        while (!predicate()) {
            pump();
            if (alive) require(running(), reason);
            require(std::chrono::duration<double>(Clock::now()-since).count()<timeout, reason);
            Sleep(100);
        }
    };
    auto exit_code=[&] {
        wait([&]{return !running();}, "exit timeout", 120, false);
        DWORD code=999; require(GetExitCodeProcess(pi.hProcess,&code), "exit code");
        CloseHandle(pi.hProcess); pi.hProcess=nullptr;
        return code;
    };
    try {
        science_launch(command, pi, "run1-stdout.txt");
        // Suspend and resume during star setup (no progress is reported there): process CPU time must stop.
        wait([&]{return process_cpu_seconds(pi.hProcess)>2.0;}, "app did not start working", 120, true);
        require(shm->process_control_request.send_msg("<suspend/>"), "send suspend");
        Sleep(1500);
        double before=process_cpu_seconds(pi.hProcess);
        for (int n=0; n<30; ++n) { pump(); require(running(), "app exited while suspended"); Sleep(100); }
        double suspended=process_cpu_seconds(pi.hProcess)-before;
        require(suspended<0.5, "CPU time grew while suspended");
        require(shm->process_control_request.send_msg("<resume/>"), "send resume");
        before=process_cpu_seconds(pi.hProcess);
        wait([&]{return process_cpu_seconds(pi.hProcess)-before>2.0;}, "no CPU after resume", 120, true);
        // First checkpoint in the step loop: quit there.
        wait([&]{return fraction>0 && checkpoint>0;}, "no progress or checkpoint report", 1800, true);
        double first=fraction;
        require(shm->process_control_request.send_msg("<quit/>"), "send quit");
        require(exit_code()==0, "quit exit code");
        require(!exists(BOINC_FINISH_CALLED_FILE), "boinc_finish called on quit (task finished before the quit)");
        require(exists("nbody_checkpoint"), "no checkpoint after quit");
        double quit_fraction=fraction;
        ipc.reset_msgs(); fraction=0;
        science_launch(command, pi, "run2-stdout.txt");
        wait([&]{return !running();}, "completion timeout", 7200, false);
        require(exit_code()==0, "completion exit code");
        require(exists(BOINC_FINISH_CALLED_FILE), "boinc_finish not called");
        require(contents("run2-stdout.txt").find("Resumed from checkpoint")!=std::string::npos, "relaunch did not resume");
        printf("PASS science: progress %.4f, suspended CPU %.3f s, quit at %.4f with checkpoint, resumed and finished\n",
               first, suspended, quit_fraction);
    } catch (...) {
        if (pi.hProcess) { TerminateProcess(pi.hProcess, 99); WaitForSingleObject(pi.hProcess, 5000); CloseHandle(pi.hProcess); }
        throw;
    }
}
