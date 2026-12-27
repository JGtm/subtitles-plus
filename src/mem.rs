//! Reads the game's memory without being able to crash it: Windows copies the
//! bytes and says no when an address isn't there, instead of raising a fault.

use windows_sys::Win32::System::Diagnostics::Debug::ReadProcessMemory;
use windows_sys::Win32::System::Threading::GetCurrentProcess;

/// Types that any bytes are a valid value of.
pub trait Plain: Copy + Default {}
impl Plain for u8 {}
impl Plain for u16 {}
impl Plain for u32 {}
impl Plain for i32 {}
impl Plain for u64 {}
impl Plain for f32 {}
impl Plain for f64 {}

/// Fills `out` from `at`; false when any of it can't be read.
pub fn copy<T: Plain>(at: usize, out: &mut [T]) -> bool {
    let mut done = 0;
    // SAFETY: `out` is writable for its size, and `T` is plain data.
    let ok = unsafe {
        ReadProcessMemory(GetCurrentProcess(), at as *const _, out.as_mut_ptr().cast(), size_of_val(out), &mut done)
    };
    ok != 0 && done == size_of_val(out)
}

pub fn read<T: Plain>(at: usize) -> Option<T> {
    let mut value = [T::default()];
    copy(at, &mut value).then_some(value[0])
}

/// The text at `at`, up to its zero byte; `None` if that isn't in reach.
pub fn text(at: usize) -> Option<String> {
    let mut found = Vec::new();
    // Piece by piece, since the memory may end soon after the text does.
    while found.len() < 512 {
        let next = at + found.len();
        let mut piece = [0u8; 32];
        let piece = &mut piece[..32 - next % 32];
        if !copy(next, piece) {
            return None;
        }
        let end = piece.iter().position(|&b| b == 0);
        found.extend(&piece[..end.unwrap_or(piece.len())]);
        if end.is_some() {
            return Some(String::from_utf8_lossy(&found).into_owned());
        }
    }
    None
}

/// The address, if something can be there.
pub fn address(p: u64) -> Option<usize> {
    (p >= 0x1_0000 && p >> 47 == 0 && p & 3 == 0).then_some(p as usize)
}

/// Follows the pointer stored at `at`.
pub fn pointer(at: usize) -> Option<usize> {
    address(read(at)?)
}
