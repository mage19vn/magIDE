//! Assign suspended Windows processes to a kill-on-close Job Object before resuming.
use std::{
    io,
    process::{Child, Command},
};
#[cfg(windows)]
mod platform {
    use super::*;
    use std::{
        ffi::c_void,
        mem::{size_of, zeroed},
        os::windows::{io::AsRawHandle, process::CommandExt},
        ptr::null_mut,
    };
    type Handle = *mut c_void;
    #[repr(C)]
    struct BasicLimits {
        process_time: i64,
        job_time: i64,
        flags: u32,
        min_ws: usize,
        max_ws: usize,
        active: u32,
        affinity: usize,
        priority: u32,
        scheduling: u32,
    }
    #[repr(C)]
    struct ExtendedLimits {
        basic: BasicLimits,
        io: [u64; 6],
        process_memory: usize,
        job_memory: usize,
        peak_process: usize,
        peak_job: usize,
    }
    #[repr(C)]
    struct ThreadEntry {
        size: u32,
        usage: u32,
        thread_id: u32,
        owner_id: u32,
        base_priority: i32,
        delta_priority: i32,
        flags: u32,
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn CreateJobObjectW(attributes: Handle, name: *const u16) -> Handle;
        fn SetInformationJobObject(job: Handle, class: i32, info: *const c_void, size: u32) -> i32;
        fn AssignProcessToJobObject(job: Handle, process: Handle) -> i32;
        fn TerminateJobObject(job: Handle, code: u32) -> i32;
        fn QueryInformationJobObject(
            job: Handle,
            class: i32,
            info: *mut c_void,
            size: u32,
            returned: *mut u32,
        ) -> i32;
        fn CloseHandle(handle: Handle) -> i32;
        fn CreateToolhelp32Snapshot(flags: u32, process_id: u32) -> Handle;
        fn Thread32First(snapshot: Handle, entry: *mut ThreadEntry) -> i32;
        fn Thread32Next(snapshot: Handle, entry: *mut ThreadEntry) -> i32;
        fn OpenThread(access: u32, inherit: i32, id: u32) -> Handle;
        fn ResumeThread(thread: Handle) -> u32;
    }
    pub struct Tree(Handle);
    // SAFETY: one owner; Windows permits job handles to be used across threads.
    unsafe impl Send for Tree {}
    impl Tree {
        pub fn spawn(command: &mut Command) -> io::Result<(Child, Self)> {
            // SAFETY: FFI structures use Win64 layouts; all handles have bounded ownership.
            unsafe {
                let job = CreateJobObjectW(null_mut(), std::ptr::null());
                if job.is_null() {
                    return Err(io::Error::last_os_error());
                }
                let tree = Self(job);
                let mut limits: ExtendedLimits = zeroed();
                limits.basic.flags = 0x2000; // KILL_ON_JOB_CLOSE; do not allow breakaway.
                if SetInformationJobObject(
                    job,
                    9,
                    &limits as *const _ as _,
                    size_of::<ExtendedLimits>() as u32,
                ) == 0
                {
                    return Err(io::Error::last_os_error());
                }
                command.creation_flags(0x08000004); // NO_WINDOW | SUSPENDED.
                let mut child = command.spawn()?;
                if AssignProcessToJobObject(job, child.as_raw_handle()) == 0 {
                    let error = io::Error::last_os_error();
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(error);
                }
                let snapshot = CreateToolhelp32Snapshot(4, 0);
                let mut resumed = false;
                if snapshot as isize != -1 {
                    let mut entry: ThreadEntry = zeroed();
                    entry.size = size_of::<ThreadEntry>() as u32;
                    let mut found = Thread32First(snapshot, &mut entry);
                    while found != 0 {
                        if entry.owner_id == child.id() {
                            let thread = OpenThread(2, 0, entry.thread_id);
                            if !thread.is_null() {
                                resumed = ResumeThread(thread) != u32::MAX;
                                CloseHandle(thread);
                            }
                            break;
                        }
                        found = Thread32Next(snapshot, &mut entry);
                    }
                    CloseHandle(snapshot);
                }
                if !resumed {
                    tree.kill();
                    let _ = child.wait();
                    return Err(io::Error::other("Cannot resume assigned process"));
                }
                Ok((child, tree))
            }
        }
        pub fn kill(&self) {
            unsafe {
                TerminateJobObject(self.0, 1);
                let start = std::time::Instant::now();
                while start.elapsed() < std::time::Duration::from_secs(1) {
                    let mut accounting = [0u64; 6];
                    if QueryInformationJobObject(
                        self.0,
                        1,
                        accounting.as_mut_ptr() as _,
                        48,
                        null_mut(),
                    ) == 0
                    {
                        break;
                    }
                    // JOBOBJECT_BASIC_ACCOUNTING_INFORMATION.ActiveProcesses at byte 40.
                    if accounting[5] as u32 == 0 {
                        break;
                    }
                    std::thread::sleep(std::time::Duration::from_millis(5));
                }
            }
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }
}
#[cfg(unix)]
mod platform {
    use super::*;
    use std::os::unix::process::CommandExt;
    unsafe extern "C" {
        fn kill(pid: i32, signal: i32) -> i32;
    }
    pub struct Tree(u32);
    impl Tree {
        pub fn spawn(command: &mut Command) -> io::Result<(Child, Self)> {
            let child = command.process_group(0).spawn()?;
            let tree = Self(child.id());
            Ok((child, tree))
        }
        pub fn kill(&self) {
            unsafe {
                kill(-(self.0 as i32), 9);
            }
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            self.kill();
        }
    }
}
pub use platform::Tree;
