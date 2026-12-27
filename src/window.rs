//! The fallback: a see-through window over the game, for setups without VISE.
//! It copies the look of the game's subtitles as well as Windows can.

use std::sync::atomic::{AtomicI32, Ordering::Relaxed};
use std::time::{Duration, Instant};

use windows_sys::Win32::Foundation::{HWND, LPARAM, LRESULT, POINT, RECT, SIZE, WPARAM};
use windows_sys::Win32::Graphics::Gdi::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::Threading::GetCurrentProcessId;
use windows_sys::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetThreadDpiAwarenessContext};
use windows_sys::Win32::UI::WindowsAndMessaging::*;
use windows_sys::core::{BOOL, w};

use crate::log::log;
use crate::paint;
use crate::vicehook::stage;

const TEXT: [u8; 3] = [0xe6, 0xe6, 0xe6];

static SIZE_OPTION: AtomicI32 = AtomicI32::new(1);
static BACKGROUND_OPTION: AtomicI32 = AtomicI32::new(0);

/// Follows the game's subtitle size (1 to 3) and background (0 to 2) options.
pub fn look(size: i32, background: i32) {
    SIZE_OPTION.store(size, Relaxed);
    BACKGROUND_OPTION.store(background, Relaxed);
}

/// A line as the window needs it: name, color of the name, text.
type Row = (String, [u8; 3], String);
/// A word, how far from the left it goes, and its color.
type Word = (i32, String, [u8; 3]);

struct Dc(HDC, Vec<HGDIOBJ>);

impl Drop for Dc {
    fn drop(&mut self) {
        // SAFETY: a DC and objects made by `Dc`'s owner, used nowhere else.
        unsafe {
            DeleteDC(self.0);
            self.1.iter().for_each(|&o| _ = DeleteObject(o));
        }
    }
}

struct Picture {
    dc: Dc,
    size: SIZE,
}

fn utf16(s: &str) -> Vec<u16> {
    s.encode_utf16().collect()
}

/// Draws the rows, centred and wrapped, for a game this many pixels large.
fn draw(rows: &[Row], width: i32, height: i32, (size, background): (i32, i32)) -> Option<Picture> {
    // Capital top to descender, measured in the game at 1080p: 22 and 30 px
    // for Small and Medium; Large follows the same steps.
    let px = [22, 30, 38][(size - 1).clamp(0, 2) as usize] * height / 1080;
    if rows.is_empty() || px < 6 {
        return None;
    }
    // SAFETY: GDI calls on objects created here and freed with `Dc`.
    unsafe {
        let mut dc = Dc(CreateCompatibleDC(std::ptr::null_mut()), Vec::new());
        let font = CreateFontW(
            -(px * 27 / 25),
            0,
            0,
            0,
            FW_MEDIUM as i32,
            0,
            0,
            0,
            DEFAULT_CHARSET as u32,
            0,
            0,
            ANTIALIASED_QUALITY as u32,
            0,
            w!("Segoe UI"),
        );
        dc.1.push(font);
        SelectObject(dc.0, font);
        let measure = |s: &str| {
            let (t, mut size) = (utf16(s), SIZE::default());
            GetTextExtentPoint32W(dc.0, t.as_ptr(), t.len() as i32, &mut size);
            size
        };
        let (space, line) = (measure(" ").cx, measure("Ag").cy);
        let limit = width * 62 / 100;
        // Each line's words and its width.
        let mut lines: Vec<(Vec<Word>, i32)> = Vec::new();
        for (name, color, text) in rows {
            lines.push((Vec::new(), 0));
            let name = (!name.is_empty()).then(|| (format!("{name}:"), *color));
            for (word, color) in name.into_iter().chain(text.split_whitespace().map(|w| (w.to_owned(), TEXT))) {
                let cx = measure(&word).cx;
                let mut at = lines.last_mut()?;
                if at.1 > 0 && at.1 + space + cx > limit {
                    lines.push((Vec::new(), 0));
                    at = lines.last_mut()?;
                }
                let x = if at.1 > 0 { at.1 + space } else { 0 };
                at.0.push((x, word, color));
                at.1 = x + cx;
            }
        }
        let edge = (height / 720).clamp(1, 4);
        let pad = edge * 2 + if background > 0 { px / 3 } else { 0 };
        let size = SIZE { cx: lines.iter().map(|l| l.1).max()? + 2 * pad, cy: lines.len() as i32 * line + 2 * pad };
        let header = BITMAPINFOHEADER {
            biSize: size_of::<BITMAPINFOHEADER>() as u32,
            biWidth: size.cx,
            biHeight: -size.cy,
            biPlanes: 1,
            biBitCount: 32,
            ..Default::default()
        };
        let info = BITMAPINFO { bmiHeader: header, ..Default::default() };
        let mut bits = std::ptr::null_mut();
        let bitmap = CreateDIBSection(dc.0, &info, DIB_RGB_COLORS, &mut bits, std::ptr::null_mut(), 0);
        if bitmap.is_null() || bits.is_null() {
            return None;
        }
        SelectObject(dc.0, bitmap);
        dc.1.push(bitmap);
        let (w, h) = (size.cx as usize, size.cy as usize);
        let pixels = std::slice::from_raw_parts_mut(bits.cast::<[u8; 4]>(), w * h);
        SetBkMode(dc.0, TRANSPARENT as i32);
        let print = |white: bool| {
            for (i, (words, cx)) in lines.iter().enumerate() {
                for (x, word, [r, g, b]) in words {
                    let color =
                        if white { 0xff_ffff } else { u32::from(*r) | u32::from(*g) << 8 | u32::from(*b) << 16 };
                    SetTextColor(dc.0, color);
                    let t = utf16(word);
                    TextOutW(dc.0, (size.cx - cx) / 2 + x, pad + i as i32 * line, t.as_ptr(), t.len() as i32);
                }
            }
            GdiFlush();
        };
        // White first: how much of each pixel the letters cover.
        print(true);
        let cover: Vec<u8> = pixels.iter().map(|p| p[1]).collect();
        pixels.fill([0; 4]);
        print(false);
        let back = [0, 110, 235][background.clamp(0, 2) as usize];
        let e = edge as usize;
        for y in 0..h {
            for x in 0..w {
                let mut near = 0;
                for yy in y.saturating_sub(e)..(y + e + 1).min(h) {
                    for xx in x.saturating_sub(e)..(x + e + 1).min(w) {
                        near = near.max(cover[yy * w + xx]);
                    }
                }
                // A soft dark edge, then the letters over it.
                let shade = (u32::from(near) * 200 / 255) as u8;
                pixels[y * w + x][3] = cover[y * w + x].max(shade).max(back);
            }
        }
        Some(Picture { dc, size })
    }
}

unsafe extern "system" fn on_message(window: HWND, message: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if message == WM_NCHITTEST {
        return HTTRANSPARENT as LRESULT;
    }
    // SAFETY: the default handling of our own window's messages.
    unsafe { DefWindowProcW(window, message, wp, lp) }
}

/// The game's window: the largest one this process shows, ours aside.
fn game_window(ours: HWND) -> Option<HWND> {
    struct Best(HWND, i64, HWND);
    unsafe extern "system" fn each(window: HWND, best: LPARAM) -> BOOL {
        // SAFETY: `best` points at the `Best` below for the whole enumeration.
        unsafe {
            let best = &mut *(best as *mut Best);
            let (mut owner, mut r) = (0, RECT::default());
            GetWindowThreadProcessId(window, &mut owner);
            if owner == GetCurrentProcessId()
                && window != best.0
                && IsWindowVisible(window) != 0
                && GetClientRect(window, &mut r) != 0
            {
                let area = i64::from(r.right) * i64::from(r.bottom);
                if area > best.1 {
                    (best.1, best.2) = (area, window);
                }
            }
            1
        }
    }
    let mut best = Best(ours, 0, std::ptr::null_mut());
    // SAFETY: `each` only runs during this call.
    unsafe { EnumWindows(Some(each), &raw mut best as LPARAM) };
    (!best.2.is_null()).then_some(best.2)
}

fn rows(now: Instant) -> Vec<Row> {
    let stage = stage();
    if !stage.window {
        return Vec::new();
    }
    let color = |i: Option<u8>| {
        let i = i.map(usize::from)?;
        stage.palette.get(i).map(|c| c.rgb).or(paint::WANTED.get(i).copied())
    };
    stage
        .wants()
        .iter()
        .filter(|w| w.until > now)
        .map(|w| (w.name.clone().unwrap_or_default(), color(w.color).unwrap_or(TEXT), w.text.clone()))
        .collect()
}

/// Shows the stage's lines over the game for good. `hidden` is asked every
/// frame, for the pause menu.
pub fn run(hidden: impl Fn() -> bool) {
    // SAFETY: an ordinary window that lives and dies on this thread.
    unsafe {
        SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let instance = GetModuleHandleW(std::ptr::null());
        let class = WNDCLASSW {
            lpfnWndProc: Some(on_message),
            hInstance: instance,
            lpszClassName: w!("SubtitlesPlus"),
            ..Default::default()
        };
        RegisterClassW(&class);
        let window = CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            w!("SubtitlesPlus"),
            w!("SubtitlesPlus"),
            WS_POPUP,
            0,
            0,
            1,
            1,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            instance,
            std::ptr::null(),
        );
        if window.is_null() {
            log!("Couldn't create the subtitle window");
            return;
        }
        let mut drawn = None;
        let mut up = false;
        let mut game = None;
        let mut frame = 0u32;
        loop {
            let mut message = MSG::default();
            while PeekMessageW(&mut message, std::ptr::null_mut(), 0, 0, PM_REMOVE) != 0 {
                DispatchMessageW(&message);
            }
            if frame.is_multiple_of(64) {
                game = game_window(window);
            }
            let rows = if hidden() { Vec::new() } else { rows(Instant::now()) };
            let look = (SIZE_OPTION.load(Relaxed), BACKGROUND_OPTION.load(Relaxed));
            let mut show = false;
            if let Some(game) = game.filter(|&g| !rows.is_empty() && GetForegroundWindow() == g && IsIconic(g) == 0) {
                let (mut r, mut corner) = (RECT::default(), POINT::default());
                GetClientRect(game, &mut r);
                ClientToScreen(game, &mut corner);
                let now = Some((rows, (corner.x, corner.y, r.right, r.bottom), look));
                show = now == drawn;
                if !show
                    && let Some((rows, ..)) = &now
                    && let Some(p) = draw(rows, r.right, r.bottom, look)
                {
                    let at = POINT {
                        x: corner.x + (r.right - p.size.cx) / 2,
                        y: corner.y + r.bottom - r.bottom * 9 / 100 - p.size.cy,
                    };
                    let blend = BLENDFUNCTION {
                        BlendOp: AC_SRC_OVER as u8,
                        BlendFlags: 0,
                        SourceConstantAlpha: 255,
                        AlphaFormat: AC_SRC_ALPHA as u8,
                    };
                    let zero = POINT::default();
                    UpdateLayeredWindow(
                        window,
                        std::ptr::null_mut(),
                        &at,
                        &p.size,
                        p.dc.0,
                        &zero,
                        0,
                        &blend,
                        ULW_ALPHA,
                    );
                    drawn = now;
                    show = true;
                }
            }
            if show != up {
                up = show;
                ShowWindow(window, if show { SW_SHOWNOACTIVATE } else { SW_HIDE });
                if show {
                    SetWindowPos(window, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                }
            }
            frame = frame.wrapping_add(1);
            std::thread::sleep(Duration::from_millis(15));
        }
    }
}
