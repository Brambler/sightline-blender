//! Finding Blender, and starting it.

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

use crate::request::read_json;

/// Where the player's own choice is written, when they had to point at one.
const CHOSEN: &str = "blender.txt";

#[derive(Debug, Clone, PartialEq)]
pub struct Blender {
    pub program: PathBuf,
    /// Major and minor, when it could be read.
    pub version: Option<(u32, u32)>,
    pub from: &'static str,
}

/// The versions the scenes are made for, from `worker.json`.
pub struct Wanted {
    pub min: (u32, u32),
    pub below: (u32, u32),
}

impl Wanted {
    pub fn read(home: &Path) -> Option<Self> {
        let doc = read_json(&home.join("worker.json")).ok()?;
        let v = |k: &str| version(doc["blender"][k].as_str()?);
        Some(Self {
            min: v("min")?,
            below: v("below")?,
        })
    }

    pub fn takes(&self, b: &Blender) -> bool {
        b.version.is_some_and(|v| self.min <= v && v < self.below)
    }

    pub fn name(&self) -> String {
        format!("Blender {}.{}", self.min.0, self.min.1)
    }
}

/// "5.3", "5.3.1.0" or "Blender 5.3" as (5, 3).
fn version(text: &str) -> Option<(u32, u32)> {
    let text = text.trim_start_matches(|c: char| !c.is_ascii_digit());
    let mut parts = text.split(|c: char| !c.is_ascii_digit());
    Some((parts.next()?.parse().ok()?, parts.next()?.parse().ok()?))
}

/// Every Blender on this PC that is easy to find; the one the player chose
/// first, then the newest.
pub fn all(data: Option<&Path>) -> Vec<Blender> {
    let chosen = data
        .and_then(|d| std::fs::read_to_string(d.join(CHOSEN)).ok())
        .map(|t| PathBuf::from(t.trim()))
        .filter(|p| p.is_file())
        .map(|p| Blender {
            version: file_version(&p),
            program: p,
            from: "the one you chose",
        });
    let mut found: Vec<Blender> = store().into_iter().collect();
    let dir = |name: &str| std::env::var_os(name).map(PathBuf::from);
    if let Some(d) = dir("ProgramFiles") {
        let entries = std::fs::read_dir(d.join("Blender Foundation"));
        for e in entries.into_iter().flatten().flatten() {
            let program = e.path().join("blender.exe");
            if program.is_file() {
                let version = file_version(&program);
                found.push(Blender {
                    program,
                    version,
                    from: "Program Files",
                });
            }
        }
    }
    if let Some(d) = dir("ProgramFiles(x86)") {
        let program = d.join("Steam/steamapps/common/Blender/blender.exe");
        if program.is_file() {
            let version = file_version(&program);
            found.push(Blender {
                program,
                version,
                from: "Steam",
            });
        }
    }
    found.sort_by_key(|b| std::cmp::Reverse(b.version));
    chosen.into_iter().chain(found).collect()
}

pub fn choose(data: &Path, program: &Path) -> std::io::Result<()> {
    std::fs::write(data.join(CHOSEN), program.to_string_lossy().as_bytes())
}

pub fn forget(data: &Path) {
    let _ = std::fs::remove_file(data.join(CHOSEN));
}

/// The one to use, or what to tell the player.
pub fn find(home: &Path, data: Option<&Path>) -> Result<Blender, String> {
    let wanted = Wanted::read(home)
        .ok_or("The add-on's files are damaged. Repair it under Settings > Add-ons.")?;
    let all = all(data);
    if let Some(b) = all.iter().find(|b| wanted.takes(b)) {
        return Ok(b.clone());
    }
    let need = wanted.name();
    Err(match all.first().and_then(|b| b.version) {
        Some((a, b)) => format!(
            "{need} isn't on this PC, only {a}.{b}. Get it from blender.org or the Microsoft Store."
        ),
        None => format!("{need} isn't on this PC. Get it from blender.org or the Microsoft Store."),
    })
}

/// Where Blender is started in. Windows also looks for libraries there, so
/// never in the render folder, which can come from somebody else.
fn own_folder(blender: &Path) -> &Path {
    blender.parent().filter(|p| p.is_dir()).unwrap_or(blender)
}

/// Set for a Blender that may stop once the scene is made, for a new one to
/// draw it (`files.Again` in the worker).
pub const AGAIN: &str = "SIGHTLINE_BLENDER_AGAIN";

/// Blender without a window, without the player's own Blender settings and
/// add-ons, and without running scripts found inside `.blend` files.
pub fn background(blender: &Path, worker: &Path, args: &[OsString]) -> Command {
    let mut c = Command::new(blender);
    c.args([
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--python-exit-code",
        "1",
        "--python",
    ])
    .arg(worker)
    .arg("--")
    .args(args)
    // The worker ends itself when this program is gone, however it went
    // (`with_its_program` in run.py). A job object can't do it:
    // the Microsoft Store's Blender isn't in the job of whoever starts it.
    .env("SIGHTLINE_BLENDER_PROGRAM", std::process::id().to_string())
    .env_remove(AGAIN)
    .current_dir(own_folder(blender))
    // Not this program's own: Sightline takes the folder for busy while
    // anything still holds that.
    .stdin(Stdio::null())
    .stdout(Stdio::null())
    .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        use windows_sys::Win32::System::Threading::{
            BELOW_NORMAL_PRIORITY_CLASS, CREATE_NO_WINDOW,
        };
        // The PC stays usable while it renders.
        c.creation_flags(CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS);
    }
    c
}

/// Blender's window for the player, with their own settings, but the file's
/// scripts stay off: the render folder can come from somebody else.
pub fn window(blender: &Path, scene: &Path) -> Command {
    let mut c = Command::new(blender);
    c.arg("--disable-autoexec")
        .arg(scene)
        .current_dir(own_folder(blender))
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    c
}

/// Ends a process and everything it started.
pub fn end_all(pid: u32) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        use windows_sys::Win32::System::Threading::CREATE_NO_WINDOW;
        let root = std::env::var_os("SystemRoot")
            .map_or_else(|| PathBuf::from("C:/Windows"), PathBuf::from);
        let _ = Command::new(root.join("System32/taskkill.exe"))
            .args(["/T", "/F", "/PID", &pid.to_string()])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
}

/// End a Blender and what it started, by its process id.
pub fn end(child: &mut Child) {
    end_all(child.id());
    let _ = child.kill();
    let _ = child.wait();
}

fn wide(text: &std::ffi::OsStr) -> Vec<u16> {
    use std::os::windows::ffi::OsStrExt;
    text.encode_wide().chain([0]).collect()
}

/// The Microsoft Store's Blender. Its launcher is an app alias: it can be
/// started but not opened, so its version is the package's.
fn store() -> Option<Blender> {
    let program = local_app_data()?.join("Microsoft/WindowsApps/blender-launcher.exe");
    std::fs::symlink_metadata(&program).ok()?;
    Some(Blender {
        program,
        version: store_version(),
        from: "the Microsoft Store",
    })
}

/// From Windows, not from `LOCALAPPDATA`: a Sightline that is being tried
/// out has that point at a folder of its own.
fn local_app_data() -> Option<PathBuf> {
    use std::os::windows::ffi::OsStringExt;
    use windows_sys::Win32::System::Com::CoTaskMemFree;
    use windows_sys::Win32::UI::Shell::{FOLDERID_LocalAppData, SHGetKnownFolderPath};
    let mut path = std::ptr::null_mut();
    // SAFETY: on success `path` is a string that ends with a zero, and it is
    // freed either way, as the function's documentation asks.
    unsafe {
        let found =
            SHGetKnownFolderPath(&FOLDERID_LocalAppData, 0, std::ptr::null_mut(), &mut path) == 0;
        let text = found.then(|| {
            let length = (0..).take_while(|i| *path.add(*i) != 0).count();
            std::ffi::OsString::from_wide(std::slice::from_raw_parts(path, length))
        });
        CoTaskMemFree(path.cast());
        text.map(PathBuf::from)
    }
}

fn store_version() -> Option<(u32, u32)> {
    use windows_sys::Win32::Storage::Packaging::Appx::GetPackagesByPackageFamily;
    let family = wide("BlenderFoundation.Blender_ppwjx1n5r4v9t".as_ref());
    let (mut count, mut length) = (0u32, 0u32);
    // SAFETY: the first call only asks for the sizes; the second gets
    // buffers of exactly those.
    let names = unsafe {
        GetPackagesByPackageFamily(
            family.as_ptr(),
            &mut count,
            std::ptr::null_mut(),
            &mut length,
            std::ptr::null_mut(),
        );
        let mut starts = vec![std::ptr::null_mut(); count as usize];
        let mut text = vec![0u16; length as usize];
        if count == 0
            || GetPackagesByPackageFamily(
                family.as_ptr(),
                &mut count,
                starts.as_mut_ptr(),
                &mut length,
                text.as_mut_ptr(),
            ) != 0
        {
            return None;
        }
        text
    };
    // BlenderFoundation.Blender_5.3.1.0_x64__ppwjx1n5r4v9t, one after another.
    names
        .split(|c| *c == 0)
        .map(String::from_utf16_lossy)
        .filter_map(|n| version(n.split('_').nth(1)?))
        .max()
}

/// The version a program's file says it has.
pub fn file_version(program: &Path) -> Option<(u32, u32)> {
    use windows_sys::Win32::Storage::FileSystem::{
        GetFileVersionInfoSizeW, GetFileVersionInfoW, VS_FIXEDFILEINFO, VerQueryValueW,
    };
    let file = wide(program.as_os_str());
    // SAFETY: the buffer has the size Windows asked for, and what
    // VerQueryValueW points to lies inside it.
    unsafe {
        let size = GetFileVersionInfoSizeW(file.as_ptr(), std::ptr::null_mut());
        if size == 0 {
            return None;
        }
        let mut data = vec![0u8; size as usize];
        if GetFileVersionInfoW(file.as_ptr(), 0, size, data.as_mut_ptr().cast()) == 0 {
            return None;
        }
        let (mut at, mut length) = (std::ptr::null_mut(), 0u32);
        let root = wide("\\".as_ref());
        if VerQueryValueW(data.as_ptr().cast(), root.as_ptr(), &mut at, &mut length) == 0
            || (length as usize) < size_of::<VS_FIXEDFILEINFO>()
        {
            return None;
        }
        let info = at.cast::<VS_FIXEDFILEINFO>().read_unaligned();
        Some((info.dwFileVersionMS >> 16, info.dwFileVersionMS & 0xffff))
    }
}

/// Ask the player where Blender is. `None` when they closed the window.
pub fn ask() -> Option<PathBuf> {
    use windows_sys::Win32::UI::Controls::Dialogs::{
        GetOpenFileNameW, OFN_FILEMUSTEXIST, OFN_NOCHANGEDIR, OPENFILENAMEW,
    };
    let filter: Vec<u16> = "Blender\0blender.exe\0\0".encode_utf16().collect();
    let title = wide("Where is blender.exe?".as_ref());
    let mut name = vec![0u16; 4096];
    let mut asked = OPENFILENAMEW {
        lStructSize: size_of::<OPENFILENAMEW>() as u32,
        lpstrFilter: filter.as_ptr(),
        lpstrFile: name.as_mut_ptr(),
        nMaxFile: name.len() as u32,
        lpstrTitle: title.as_ptr(),
        Flags: OFN_FILEMUSTEXIST | OFN_NOCHANGEDIR,
        ..Default::default()
    };
    // SAFETY: every pointer is to a buffer above that outlives the call.
    if unsafe { GetOpenFileNameW(&mut asked) } == 0 {
        return None;
    }
    let end = name.iter().position(|c| *c == 0)?;
    Some(PathBuf::from(String::from_utf16_lossy(&name[..end])))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn versions_are_read_and_compared() {
        assert_eq!(version("5.3"), Some((5, 3)));
        assert_eq!(version("5.3.1.0"), Some((5, 3)));
        assert_eq!(version("Blender 4.10"), Some((4, 10)));
        assert_eq!(version("none"), None);
        let w = Wanted {
            min: (5, 3),
            below: (5, 4),
        };
        let b = |version| Blender {
            program: "b".into(),
            version,
            from: "",
        };
        assert!(w.takes(&b(Some((5, 3)))));
        for v in [Some((5, 2)), Some((5, 4)), Some((4, 10)), None] {
            assert!(!w.takes(&b(v)), "{v:?}");
        }
    }

    /// A render folder can come from somebody else, and a `.blend` file can
    /// hold scripts.
    #[test]
    fn no_start_runs_a_files_scripts() {
        let args = |c: &Command| -> Vec<String> {
            c.get_args()
                .map(|a| a.to_string_lossy().into_owned())
                .collect()
        };
        let a = args(&background(
            Path::new("b"),
            Path::new("run.py"),
            &["make".into()],
        ));
        assert_eq!(
            a[..3],
            ["--background", "--factory-startup", "--disable-autoexec"]
        );
        assert_eq!(a[a.len() - 3..], ["run.py", "--", "make"]);
        // Blender reads its options in order: it has to come before the file.
        assert_eq!(
            args(&window(Path::new("b"), Path::new("s.blend"))),
            ["--disable-autoexec", "s.blend"]
        );
    }
}
