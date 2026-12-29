//! Whether there is a newer version on GitHub. It only asks which one is the
//! latest, once, and downloads nothing.

/// This one.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
/// GitHub answers with the address of the latest release, and that ends in its
/// version. (NativeQuit by 0xAuro asks that way.)
const LATEST: &str = "/nemojinn/subtitles-plus/releases/latest";

/// "1.2.0" as numbers, `None` for anything that isn't a finished version.
fn numbers(version: &str) -> Option<[u32; 3]> {
    let parts: Vec<_> = version.split('.').map(|part| part.parse().ok()).collect::<Option<_>>()?;
    parts.try_into().ok()
}

/// The version at the end of an address like ".../releases/tag/v1.2.0", if it's
/// newer than ours.
fn newer(address: &str, ours: &str) -> Option<String> {
    let (_, version) = address.trim().rsplit_once("/releases/tag/")?;
    let version = version.trim_start_matches(['v', 'V']);
    (numbers(version)? > numbers(ours)?).then(|| version.to_owned())
}

/// The latest version, if it's newer than ours. The error is what kept us from
/// finding out. Takes a few seconds at most.
#[cfg(windows)]
pub fn look() -> Result<Option<String>, &'static str> {
    use windows_sys::Win32::Networking::WinHttp::*;
    use windows_sys::w;

    struct Handle(*mut std::ffi::c_void);
    impl Drop for Handle {
        fn drop(&mut self) {
            if !self.0.is_null() {
                // SAFETY: a handle that WinHTTP gave us, used nowhere else.
                unsafe { WinHttpCloseHandle(self.0) };
            }
        }
    }
    let path: Vec<u16> = LATEST.encode_utf16().chain([0]).collect();
    let null = std::ptr::null::<u16>;
    // SAFETY: WinHTTP calls in their order, with handles that live until the end
    // and text that ends in a zero.
    unsafe {
        let ours = Handle(WinHttpOpen(w!("SubtitlesPlus"), WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, null(), null(), 0));
        if ours.0.is_null() {
            return Err("Windows doesn't let us");
        }
        WinHttpSetTimeouts(ours.0, 5000, 5000, 5000, 5000);
        let site = Handle(WinHttpConnect(ours.0, w!("github.com"), 443, 0));
        if site.0.is_null() {
            return Err("there is no connection");
        }
        let (head, secure) = (w!("HEAD"), WINHTTP_FLAG_SECURE);
        let page = Handle(WinHttpOpenRequest(site.0, head, path.as_ptr(), null(), null(), std::ptr::null(), secure));
        if page.0.is_null() {
            return Err("there is no connection");
        }
        // The address is the answer, so there's no need to go there.
        let stay = WINHTTP_DISABLE_REDIRECTS;
        WinHttpSetOption(page.0, WINHTTP_OPTION_DISABLE_FEATURE, (&raw const stay).cast(), 4);
        if WinHttpSendRequest(page.0, null(), 0, std::ptr::null(), 0, 0, 0) == 0
            || WinHttpReceiveResponse(page.0, std::ptr::null_mut()) == 0
        {
            return Err("GitHub can't be reached");
        }
        let mut address = [0u16; 512];
        let mut bytes = size_of_val(&address) as u32;
        let to = address.as_mut_ptr().cast();
        if WinHttpQueryHeaders(page.0, WINHTTP_QUERY_LOCATION, null(), to, &mut bytes, std::ptr::null_mut()) == 0 {
            return Err("GitHub doesn't say");
        }
        let address = String::from_utf16_lossy(&address[..(bytes as usize / 2).min(address.len())]);
        Ok(newer(&address, VERSION))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_newer_version_counts() {
        let at = |tag: &str| newer(&format!("https://github.com/nemojinn/subtitles-plus/releases/tag/{tag}"), "1.9.2");
        assert_eq!(at("v1.10.0").as_deref(), Some("1.10.0"));
        assert_eq!(at("2.0.0").as_deref(), Some("2.0.0"));
        for old in ["v1.9.2", "v1.9.1", "v0.10.9", "v2.0.0-beta", "v2.0", "latest", ""] {
            assert_eq!(at(old), None, "{old}");
        }
        assert_eq!(newer("https://github.com/nemojinn/subtitles-plus/releases", "1.0.0"), None);
        assert!(numbers(VERSION).is_some());
    }
}
