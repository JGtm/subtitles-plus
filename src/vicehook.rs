//! The way into the game's own subtitle box: ViceHook's functions, which VISE
//! brings along. They are looked up while running, so the mod still loads (and
//! falls back to its own window) on a setup without VISE.

use std::ffi::{CStr, c_char, c_int, c_void};
use std::sync::{Mutex, MutexGuard, OnceLock, TryLockError};
use std::time::Instant;

use windows_sys::Win32::Foundation::HMODULE;
use windows_sys::Win32::System::LibraryLoader::{GetModuleHandleW, GetProcAddress};
use windows_sys::core::w;

use crate::game::Game;
use crate::stage::{Screen, Stage};

#[derive(Clone, Copy)]
struct Api {
    subtitle: unsafe extern "C" fn(*const c_char, c_int) -> u32,
    clear: unsafe extern "C" fn(u32) -> c_int,
    wait: unsafe extern "C" fn(u32),
}

static STAGE: Mutex<Stage> = Mutex::new(Stage::new());
static SCRIPT: OnceLock<(Api, Game)> = OnceLock::new();

pub fn stage() -> MutexGuard<'static, Stage> {
    STAGE.lock().unwrap_or_else(|e| e.into_inner())
}

struct Box3 {
    api: Api,
    game: Game,
}

impl Screen for Box3 {
    fn show(&mut self, line: &CStr, ms: i32) -> u32 {
        // SAFETY: called from our registered script, with a live string.
        unsafe { (self.api.subtitle)(line.as_ptr(), ms) }
    }
    fn clear(&mut self, handle: u32) {
        // SAFETY: as above; an expired handle is simply not found.
        unsafe { (self.api.clear)(handle) };
    }
    fn handles(&self) -> Option<[u32; 3]> {
        self.game.subtitle_handles()
    }
}

/// Runs on the game's thread for as long as the game does.
extern "C" fn script() {
    let Some(&(api, game)) = SCRIPT.get() else {
        return;
    };
    loop {
        let _ = std::panic::catch_unwind(|| {
            let mut stage = match STAGE.try_lock() {
                Ok(stage) => stage,
                Err(TryLockError::Poisoned(e)) => e.into_inner(),
                // The worker is in there; the next frame will do.
                Err(TryLockError::WouldBlock) => return,
            };
            stage.turn(Instant::now(), &mut Box3 { api, game });
        });
        // SAFETY: gives the rest of the frame back to the game.
        unsafe { (api.wait)(0) };
    }
}

#[derive(Clone, Copy, PartialEq)]
pub enum Hook {
    /// Not loaded, or not yet.
    Absent,
    /// There, but without the subtitle functions.
    TooOld,
    /// Our script is registered.
    Ready,
}

/// Registers the script if ViceHook is there.
pub fn start(module: HMODULE, game: Game) -> Hook {
    type Register = unsafe extern "C" fn(HMODULE, extern "C" fn());
    // SAFETY: names and signatures from ViceHook's published header.
    unsafe {
        let dll = GetModuleHandleW(w!("ViceHook.dll"));
        if dll.is_null() {
            return Hook::Absent;
        }
        let find = |name: &CStr| GetProcAddress(dll, name.as_ptr().cast()).map(|f| f as *const c_void);
        let (Some(subtitle), Some(clear), Some(wait), Some(register)) =
            (find(c"hudSubtitle"), find(c"hudSubtitleClear"), find(c"scriptWait"), find(c"scriptRegister"))
        else {
            return Hook::TooOld;
        };
        let api = Api {
            subtitle: std::mem::transmute::<*const c_void, unsafe extern "C" fn(*const c_char, c_int) -> u32>(subtitle),
            clear: std::mem::transmute::<*const c_void, unsafe extern "C" fn(u32) -> c_int>(clear),
            wait: std::mem::transmute::<*const c_void, unsafe extern "C" fn(u32)>(wait),
        };
        if SCRIPT.set((api, game)).is_ok() {
            std::mem::transmute::<*const c_void, Register>(register)(module, script);
        }
        Hook::Ready
    }
}
