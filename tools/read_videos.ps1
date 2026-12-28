# read_videos.ps1 -Game <the game's folder> -Out <a new folder>
#
# Only for building tv.txt; the mod doesn't need it. Looks for videos in the game's archives, apart from movies.rpf and
# audio.rpf, and writes down for each one where it is, its length and its size, and what there is to hear in it. The
# text is made from that. It opens the game's files for reading only and changes nothing in them.
#
# videos.txt: a line per video: archive, offset, type, bytes, frames, width, height, frames per second, tracks, file.
# *.snd: "VSN1", the length of the video's header and the header, the number of frames, and for each frame the length
# of its sound and that sound, for all tracks and with their lengths, as in the video. *.head: the start of a video
# whose header we can't read.
param(
    [Parameter(Mandatory = $true)] [string] $Game,
    [Parameter(Mandatory = $true)] [string] $Out
)
$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;

public static class VideoReader
{
    // Files start at whole pages in an archive.
    const int Page = 4096, Chunk = 8 << 20;
    // Lets every other program go first, on the disk too: somebody may be playing.
    const int Background = 0x10000;

    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
    [DllImport("kernel32.dll")] static extern bool SetThreadPriority(IntPtr thread, int priority);

    static int Fill(FileStream file, long at, byte[] bytes, int size)
    {
        file.Seek(at, SeekOrigin.Begin);
        int done = 0;
        for (int n; done < size && (n = file.Read(bytes, done, size - done)) > 0; done += n) { }
        return done;
    }

    static byte[] Read(FileStream file, long at, int size)
    {
        var bytes = new byte[size];
        if (Fill(file, at, bytes, size) < size) throw new EndOfStreamException();
        return bytes;
    }

    static uint U32(byte[] b, int at) { return BitConverter.ToUInt32(b, at); }

    // Whether a video starts here, going by the first 44 bytes.
    static bool Starts(byte[] b, int at, long left)
    {
        if (b[at] != 'K' || b[at + 1] != 'B' || b[at + 2] != '2') return false;
        uint frames = U32(b, at + 8), width = U32(b, at + 20), height = U32(b, at + 24);
        return (long)U32(b, at + 4) + 8 <= left && frames > 0 && frames < 1000000
            && width > 0 && width <= 8192 && height > 0 && height <= 8192 && U32(b, at + 40) <= 32;
    }

    // Writes what there is to hear; false if the header isn't laid out in a way we know.
    static bool Sound(FileStream file, long at, long size, int frames, int tracks, string output)
    {
        for (int more = 0; more <= 64; more += 4)
        {
            int table = 44 + more + tracks * 12, first = table + (frames + 1) * 4;
            if (first > size) return false;
            byte[] head = Read(file, at, first);
            // Where each frame starts, with the lowest bit for a key frame, and where the last one ends.
            if ((U32(head, table) & ~1u) != first || (U32(head, table + frames * 4) & ~1u) != size) continue;
            using (var writer = new BinaryWriter(new FileStream(output, FileMode.CreateNew, FileAccess.Write)))
            {
                writer.Write(0x314e5356);
                writer.Write(first);
                writer.Write(head);
                writer.Write(frames);
                for (int i = 0; i < frames; i++)
                {
                    long from = U32(head, table + i * 4) & ~1u, to = U32(head, table + i * 4 + 4) & ~1u;
                    long end = from;
                    for (int t = 0; t < tracks && end + 4 <= to; t++) end += 4 + U32(Read(file, at + end, 4), 0);
                    if (end > to) end = from;
                    writer.Write((int)(end - from));
                    writer.Write(Read(file, at + from, (int)(end - from)));
                }
            }
            return true;
        }
        return false;
    }

    public static void Run(string game, string folder)
    {
        if (Environment.OSVersion.Platform == PlatformID.Win32NT) SetThreadPriority(GetCurrentThread(), Background);
        var clock = Stopwatch.StartNew();
        Directory.CreateDirectory(folder);
        var buffer = new byte[Chunk];
        int count = 0;
        using (var list = new StreamWriter(new FileStream(Path.Combine(folder, "videos.txt"), FileMode.CreateNew)))
        foreach (string path in Directory.GetFiles(game, "*.rpf", SearchOption.AllDirectories))
        {
            string name = Path.GetFileNameWithoutExtension(path).ToLowerInvariant();
            if (name == "movies" || name == "audio") continue;
            int here = 0;
            using (var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete, 1,
                FileOptions.SequentialScan))
            {
                for (long at = 0; at < file.Length; at += Chunk)
                {
                    int got = Fill(file, at, buffer, Chunk);
                    for (int i = 0; i + 44 <= got; i += Page)
                    {
                        if (!Starts(buffer, i, file.Length - at - i)) continue;
                        long start = at + i, size = (long)U32(buffer, i + 4) + 8;
                        int frames = (int)U32(buffer, i + 8), tracks = (int)U32(buffer, i + 40);
                        string kind = "KB2" + (char)buffer[i + 3], output = "-";
                        if (tracks > 0)
                        {
                            output = name + "-" + start.ToString("x") + ".snd";
                            if (!Sound(file, start, size, frames, tracks, Path.Combine(folder, output)))
                            {
                                output = Path.ChangeExtension(output, ".head");
                                File.WriteAllBytes(Path.Combine(folder, output), Read(file, start, (int)Math.Min(size, 65536)));
                            }
                        }
                        list.WriteLine("{0} {1:x} {2} {3} {4} {5} {6} {7}/{8} {9} {10}", name, start, kind, size, frames,
                            U32(buffer, i + 20), U32(buffer, i + 24), U32(buffer, i + 28), U32(buffer, i + 32), tracks, output);
                        list.Flush();
                        here++;
                    }
                }
                count += here;
                Console.WriteLine("{0,6:0.0} s  {1}, {2:0.0} GB: {3} videos", clock.Elapsed.TotalSeconds, path, file.Length / 1e9, here);
            }
        }
        Console.WriteLine("{0} videos, {1:0.0} s", count, clock.Elapsed.TotalSeconds);
    }
}
'@

# .NET has its own idea of the current folder, so it gets whole paths.
$whole = { param($path) $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path) }
[VideoReader]::Run((& $whole $Game), (& $whole $Out))
