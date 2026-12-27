//! `SubtitlesPlus.log`: what the mod found and why lines do or don't show. Written
//! fresh each time the game starts.

use std::fs::File;
use std::io::Write;
use std::path::Path;
use std::sync::Mutex;
use std::time::Instant;

/// Plenty for hours of radio, and it can't fill a disk.
const LIMIT: u32 = 5000;

static LOG: Mutex<Option<(File, Instant, u32)>> = Mutex::new(None);

pub fn open(path: &Path) -> bool {
    let mut log = LOG.lock().unwrap_or_else(|e| e.into_inner());
    *log = File::create(path).ok().map(|f| (f, Instant::now(), 0));
    log.is_some()
}

pub fn write(line: std::fmt::Arguments<'_>) {
    let mut log = LOG.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((file, start, lines)) = &mut *log
        && *lines < LIMIT
    {
        *lines += 1;
        let _ = writeln!(file, "[{:9.3}] {line}", start.elapsed().as_secs_f64());
        if *lines == LIMIT {
            let _ = writeln!(file, "The log stops here to stay small. The mod keeps going.");
        }
    }
}

macro_rules! log {
    ($($t:tt)*) => { $crate::log::write(format_args!($($t)*)) };
}
pub(crate) use log;
