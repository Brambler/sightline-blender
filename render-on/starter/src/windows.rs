//! What it needs from Windows, declared by hand from Microsoft's own pages:
//! `CreateNamedPipeW` (namedpipeapi.h, winbase.h),
//! `ConvertStringSecurityDescriptorToSecurityDescriptorW` (sddl.h),
//! `DuplicateHandle` (handleapi.h), `BCryptGenRandom` (bcrypt.h),
//! `SHGetKnownFolderPath` (shlobj_core.h, knownfolders.h).

use std::ffi::{OsString, c_void};
use std::fs::File;
use std::io;
use std::os::windows::ffi::OsStringExt;
use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::ptr::null_mut;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

type Handle = *mut c_void;

const TOKEN_QUERY: u32 = 8;
/// `TokenUser` of `TOKEN_INFORMATION_CLASS`.
const TOKEN_USER: i32 = 1;
const SDDL_REVISION_1: u32 = 1;
const PIPE_ACCESS_DUPLEX: u32 = 3;
const FILE_FLAG_FIRST_PIPE_INSTANCE: u32 = 0x0008_0000;
const PIPE_REJECT_REMOTE_CLIENTS: u32 = 8;
const ERROR_BROKEN_PIPE: i32 = 109;
const ERROR_PIPE_CONNECTED: i32 = 535;
const PROCESS_DUP_HANDLE: u32 = 0x40;
const DUPLICATE_SAME_ACCESS: u32 = 2;
const BCRYPT_USE_SYSTEM_PREFERRED_RNG: u32 = 2;
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
/// Blender's start takes 4 to 5 seconds.
const START: Duration = Duration::from_secs(60);

#[repr(C)]
struct SecurityAttributes {
    length: u32,
    descriptor: *mut c_void,
    inherit: i32,
}

#[link(name = "kernel32")]
unsafe extern "system" {
    fn CreateNamedPipeW(
        name: *const u16,
        open: u32,
        mode: u32,
        instances: u32,
        out: u32,
        into: u32,
        timeout: u32,
        security: *const SecurityAttributes,
    ) -> Handle;
    fn ConnectNamedPipe(pipe: Handle, overlapped: *mut c_void) -> i32;
    fn GetNamedPipeClientProcessId(pipe: Handle, pid: *mut u32) -> i32;
    fn GetCurrentProcess() -> Handle;
    fn OpenProcess(access: u32, inherit: i32, pid: u32) -> Handle;
    fn DuplicateHandle(
        from: Handle,
        what: Handle,
        to: Handle,
        there: *mut Handle,
        access: u32,
        inherit: i32,
        options: u32,
    ) -> i32;
    fn LocalFree(memory: *mut c_void) -> *mut c_void;
}

#[link(name = "advapi32")]
unsafe extern "system" {
    fn OpenProcessToken(process: Handle, access: u32, token: *mut Handle) -> i32;
    fn GetTokenInformation(
        token: Handle,
        class: i32,
        info: *mut c_void,
        length: u32,
        needed: *mut u32,
    ) -> i32;
    fn ConvertSidToStringSidW(sid: *mut c_void, text: *mut *mut u16) -> i32;
    fn ConvertStringSecurityDescriptorToSecurityDescriptorW(
        text: *const u16,
        revision: u32,
        descriptor: *mut *mut c_void,
        size: *mut u32,
    ) -> i32;
}

#[link(name = "bcrypt")]
unsafe extern "system" {
    fn BCryptGenRandom(algorithm: *mut c_void, into: *mut u8, length: u32, flags: u32) -> i32;
}

#[repr(C)]
struct Guid(u32, u16, u16, [u8; 8]);

/// `FOLDERID_LocalAppData`.
const LOCAL_APP_DATA: Guid = Guid(
    0xF1B3_2785,
    0x6FBA,
    0x4FCF,
    [0x9D, 0x55, 0x7B, 0x8E, 0x7F, 0x15, 0x70, 0x91],
);

#[link(name = "shell32")]
unsafe extern "system" {
    fn SHGetKnownFolderPath(id: *const Guid, flags: u32, token: Handle, path: *mut *mut u16)
    -> i32;
}

#[link(name = "ole32")]
unsafe extern "system" {
    fn CoTaskMemFree(memory: *mut c_void);
}

/// This account's own AppData\Local. `LOCALAPPDATA` can name another folder:
/// a Sightline that keeps everything in a folder of its own sets it.
pub fn local_app_data() -> Result<PathBuf, String> {
    // SAFETY: the id is a constant, and `path` gets a text that ends with a
    // zero, or null. Either way it is freed here, as its page asks.
    unsafe {
        let mut path = null_mut();
        let answer = SHGetKnownFolderPath(&LOCAL_APP_DATA, 0, null_mut(), &mut path);
        let found = (answer == 0 && !path.is_null()).then(|| {
            let length = (0..).take_while(|i| *path.add(*i) != 0).count();
            PathBuf::from(OsString::from_wide(std::slice::from_raw_parts(
                path, length,
            )))
        });
        CoTaskMemFree(path.cast());
        found.ok_or_else(|| format!("Windows doesn't say where AppData is ({answer:#x})."))
    }
}

fn failed(what: &str) -> String {
    format!("{what}: {}", io::Error::last_os_error())
}

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain([0]).collect()
}

/// This account's SID as text.
fn account() -> Result<String, String> {
    // SAFETY: every pointer is to a local that lives through the call. The
    // buffer is of u64, so TOKEN_USER in it is aligned, and larger than the
    // largest SID (68 bytes) with its header.
    unsafe {
        let mut token = null_mut();
        if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut token) == 0 {
            return Err(failed("OpenProcessToken"));
        }
        let _token = OwnedHandle::from_raw_handle(token);
        let (mut user, mut needed) = ([0u64; 32], 0);
        let length = size_of_val(&user) as u32;
        let into = user.as_mut_ptr().cast();
        if GetTokenInformation(token, TOKEN_USER, into, length, &mut needed) == 0 {
            return Err(failed("GetTokenInformation"));
        }
        // TOKEN_USER begins with the pointer to the SID, which is behind it
        // in the same buffer.
        let sid = *user.as_ptr().cast::<*mut c_void>();
        let mut text = null_mut();
        if ConvertSidToStringSidW(sid, &mut text) == 0 {
            return Err(failed("ConvertSidToStringSid"));
        }
        let length = (0..).take_while(|i| *text.add(*i) != 0).count();
        let sid = String::from_utf16_lossy(std::slice::from_raw_parts(text, length));
        LocalFree(text.cast());
        Ok(sid)
    }
}

/// A pipe nobody has opened yet.
pub struct Pipe {
    pub name: String,
    handle: OwnedHandle,
}

impl Pipe {
    pub fn new() -> Result<Pipe, String> {
        let mut random = [0u8; 16];
        // SAFETY: the buffer is as long as said.
        let status = unsafe {
            BCryptGenRandom(
                null_mut(),
                random.as_mut_ptr(),
                random.len() as u32,
                BCRYPT_USE_SYSTEM_PREFERRED_RNG,
            )
        };
        if status != 0 {
            return Err(format!("BCryptGenRandom: {status:#x}"));
        }
        let random: String = random.iter().map(|b| format!("{b:02x}")).collect();
        let name = format!(r"\\.\pipe\sightline-render-on-{random}");
        // This account alone, and nothing inherited.
        let rule = wide(&format!("D:P(A;;GA;;;{})", account()?));
        // SAFETY: the strings end with 0, the descriptor is freed once the
        // pipe has its own copy, and the handle is owned from here on.
        unsafe {
            let mut descriptor = null_mut();
            if ConvertStringSecurityDescriptorToSecurityDescriptorW(
                rule.as_ptr(),
                SDDL_REVISION_1,
                &mut descriptor,
                null_mut(),
            ) == 0
            {
                return Err(failed("The rule for its pipe"));
            }
            let security = SecurityAttributes {
                length: size_of::<SecurityAttributes>() as u32,
                descriptor,
                inherit: 0,
            };
            let handle = CreateNamedPipeW(
                wide(&name).as_ptr(),
                PIPE_ACCESS_DUPLEX | FILE_FLAG_FIRST_PIPE_INSTANCE,
                PIPE_REJECT_REMOTE_CLIENTS,
                1,
                65536,
                65536,
                0,
                &security,
            );
            // Before anything else can change the last error.
            let made = (handle as isize != -1).then_some(handle);
            let made = made.ok_or_else(|| failed("CreateNamedPipe"));
            LocalFree(descriptor);
            Ok(Pipe {
                name,
                handle: OwnedHandle::from_raw_handle(made?),
            })
        }
    }

    /// Wait until the program has opened it. If it doesn't within a minute,
    /// `late` says so and gives the exit code.
    pub fn wait(self, late: impl FnOnce() -> i32 + Send + 'static) -> Result<Line, String> {
        let came = Arc::new(AtomicBool::new(false));
        let seen = came.clone();
        // Connecting can't be given up from outside, so a program that
        // doesn't come ends this one.
        std::thread::spawn(move || {
            std::thread::sleep(START);
            if !seen.load(Ordering::SeqCst) {
                std::process::exit(late());
            }
        });
        let pipe = self.handle.as_raw_handle();
        let mut pid = 0;
        // SAFETY: the pipe is open, and `pid` lives through the call.
        unsafe {
            if ConnectNamedPipe(pipe, null_mut()) == 0
                && io::Error::last_os_error().raw_os_error() != Some(ERROR_PIPE_CONNECTED)
            {
                return Err(failed("ConnectNamedPipe"));
            }
            if GetNamedPipeClientProcessId(pipe, &mut pid) == 0 {
                return Err(failed("GetNamedPipeClientProcessId"));
            }
        }
        came.store(true, Ordering::SeqCst);
        Ok(Line {
            file: File::from(self.handle),
            pid,
        })
    }
}

/// The open line to the program.
pub struct Line {
    pub file: File,
    pid: u32,
}

impl Line {
    /// Give the program a handle of its own to this one's standard input. It
    /// needs to do nothing with it: Windows closes it when the program ends.
    pub fn hand_over_stdin(&self) -> Result<(), String> {
        // SAFETY: the program has our pipe open, so the number is its own.
        // Both handles are closed by their owners.
        unsafe {
            let there = OpenProcess(PROCESS_DUP_HANDLE, 0, self.pid);
            if there.is_null() {
                return Err(failed("OpenProcess"));
            }
            let _there = OwnedHandle::from_raw_handle(there);
            let stdin = io::stdin().as_raw_handle();
            let mut theirs = null_mut();
            if DuplicateHandle(
                GetCurrentProcess(),
                stdin,
                there,
                &mut theirs,
                0,
                0,
                DUPLICATE_SAME_ACCESS,
            ) == 0
            {
                return Err(failed("DuplicateHandle"));
            }
        }
        Ok(())
    }
}

/// Whether reading stopped because the other end closed the pipe.
pub fn ended<T>(read: &io::Result<T>) -> bool {
    matches!(read, Err(e) if e.raw_os_error() == Some(ERROR_BROKEN_PIPE))
}

/// Start the Store's Blender with `boot`, which starts the program and
/// closes Blender again.
pub fn launch(boot: &Path, pipe: &str) -> Result<(), String> {
    let launcher = local_app_data()?.join(r"Microsoft\WindowsApps\blender-launcher.exe");
    if !boot.is_file() {
        return Err("Files of Render on are missing. Repair it in Settings > Add-ons.".into());
    }
    let mut c = Command::new(launcher);
    c.args(["--background", "--factory-startup", "--disable-autoexec"])
        .arg("--python")
        .arg(boot)
        .args(["--", pipe])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW);
    match c.spawn() {
        Ok(_) => Ok(()),
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            Err("Blender from the Microsoft Store isn't installed on this PC.".into())
        }
        Err(e) => Err(format!("Blender couldn't be started: {e}")),
    }
}
