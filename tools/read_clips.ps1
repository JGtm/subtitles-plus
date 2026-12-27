# read_clips.ps1 -Game <the game's folder> -List <clips.txt> -Out <clips.bin>
#
# Only for building fingerprints.bin, street.bin and police.bin; the mod doesn't need it. Finds the clips on the list
# (list_clips.py makes one) in your own game files, and writes down how many packets each has and a hash of every
# tenth one. It opens the game's files for reading only and changes nothing in them.
#
# clips.bin: "OVX1", the number of clips, for each clip in the order of the list its number of packets (0: not found)
# and those hashes, and the SHA-256 of all that.
param(
    [Parameter(Mandatory = $true)] [string] $Game,
    [Parameter(Mandatory = $true)] [string] $List,
    [Parameter(Mandatory = $true)] [string] $Out
)
$ErrorActionPreference = 'Stop'

# How the game packs its sounds, from SixNG (GPL-3.0), https://github.com/holdmysocks/SixNG: a bank starts with a
# table of its sounds. The Opus packets of a sound come in blocks of 2 KB, each with its length in front of it.
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

public static class ClipReader
{
    const int Block = 2048, Step = 10;
    // Lets every other program go first, on the disk too: somebody may be playing.
    const int Background = 0x10000;

    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
    [DllImport("kernel32.dll")] static extern bool SetThreadPriority(IntPtr thread, int priority);

    static byte[] Read(FileStream file, long at, int size)
    {
        var bytes = new byte[size];
        file.Seek(at, SeekOrigin.Begin);
        for (int done = 0; done < size; )
        {
            int n = file.Read(bytes, done, size - done);
            if (n == 0) throw new EndOfStreamException();
            done += n;
        }
        return bytes;
    }

    static ulong Fnv1a(byte[] bytes, int at, int size)
    {
        ulong h = 0xcbf29ce484222325;
        for (int i = at; i < at + size; i++) h = unchecked((h ^ bytes[i]) * 0x100000001b3);
        return h;
    }

    // Where each sound of the bank is: offset from the start of the bank, and size.
    static Dictionary<uint, int[]> Sounds(FileStream file, long bank)
    {
        byte[] h = Read(file, bank, 16);
        int size = BitConverter.ToInt32(h, 12);
        if (BitConverter.ToUInt32(h, 0) != 0x54414441 || size < 16 || size > 4 << 20)
            throw new InvalidDataException("no sounds at " + bank.ToString("x"));
        h = Read(file, bank, size);
        uint flags = BitConverter.ToUInt32(h, 4);
        int count = BitConverter.ToInt32(h, 8), entry = 16;
        if ((flags & 0x400000) != 0) entry += 4;
        if ((flags & 0x10000) != 0) entry += 2 * count;
        if ((flags & 0x200000) != 0) entry += 4 * (count + 1);
        int chunk = entry + 4 * count;
        var sounds = new Dictionary<uint, int[]>();
        for (int i = 0; i < count; i++, entry += 4)
        {
            // Its id, and how many pieces it has. Of those, 0x55 is the sound itself.
            uint e = BitConverter.ToUInt32(h, entry);
            for (uint n = e >> 29; n > 0; n--, chunk += 8)
            {
                ulong c = BitConverter.ToUInt64(h, chunk);
                if (c >> 56 == 0x55)
                    sounds[e & 0x1fffffff] = new[] { (int)(c & 0xfffffff), (int)(c >> 28 & 0xfffffff) };
            }
        }
        if (chunk != size) throw new InvalidDataException("a table we can't read at " + bank.ToString("x"));
        return sounds;
    }

    // Goes through the packets of a sound. Returns how many there are, and the hashes of every tenth.
    static int Packets(byte[] sound, List<ulong> hashes, int[] formats)
    {
        int count = 0;
        for (int block = 0; block < sound.Length; block += Block)
        {
            int end = Math.Min(block + Block, sound.Length);
            for (int at = block; at + 2 <= end; )
            {
                int size = BitConverter.ToUInt16(sound, at);
                at += 2;
                if (size == 0 || at + size > end) break;
                if (count++ % Step == 0) hashes.Add(Fnv1a(sound, at, size));
                formats[sound[at]]++;
                at += size;
            }
        }
        return count;
    }

    public static void Run(string game, string list, string output)
    {
        if (Environment.OSVersion.Platform == PlatformID.Win32NT) SetThreadPriority(GetCurrentThread(), Background);
        var clock = Stopwatch.StartNew();
        var formats = new int[256];
        var result = new MemoryStream();
        var writer = new BinaryWriter(result);
        writer.Write(0x3158564f);
        writer.Write(0);
        int clips = 0, found = 0, banks = 0, broken = 0;
        long bytes = 0, hashed = 0;
        FileStream file = null;
        foreach (string line in File.ReadLines(list))
        {
            if (line.Length == 0 || line[0] == '#') continue;
            if (line[0] == '>')
            {
                string path = Path.Combine(game, line.Substring(1).Trim().Replace('/', Path.DirectorySeparatorChar));
                if (file != null) file.Dispose();
                file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete, 1,
                    FileOptions.SequentialScan);
                Console.WriteLine("{0,6:0.0} s  {1}, {2:0.0} GB", clock.Elapsed.TotalSeconds, path, file.Length / 1e9);
                continue;
            }
            string[] words = line.Split(' ');
            long bank = long.Parse(words[0], NumberStyles.HexNumber);
            var sounds = new Dictionary<uint, int[]>();
            try { sounds = Sounds(file, bank); banks++; }
            catch (IOException e) { Console.WriteLine(e.Message); broken++; }
            catch (InvalidDataException e) { Console.WriteLine(e.Message); broken++; }
            for (int i = 1; i < words.Length; i++, clips++)
            {
                var hashes = new List<ulong>();
                int[] place;
                int packets = 0;
                if (sounds.TryGetValue(uint.Parse(words[i], NumberStyles.HexNumber), out place))
                {
                    packets = Packets(Read(file, bank + place[0], place[1]), hashes, formats);
                    bytes += place[1];
                }
                if (packets > 0) found++;
                hashed += hashes.Count;
                writer.Write(packets);
                foreach (ulong hash in hashes) writer.Write(hash);
            }
        }
        if (file != null) file.Dispose();
        writer.Seek(4, SeekOrigin.Begin);
        writer.Write(clips);
        writer.Flush();
        byte[] all = result.ToArray();
        using (var target = new FileStream(output, FileMode.Create, FileAccess.Write))
        using (var sha = SHA256.Create())
        {
            target.Write(all, 0, all.Length);
            target.Write(sha.ComputeHash(all), 0, 32);
        }
        Console.WriteLine("{0} of {1} clips in {2} banks, {3} banks broken", found, clips, banks, broken);
        Console.WriteLine("{0:0.0} GB read, {1} hashes, {2:0.0} s", bytes / 1e9, hashed, clock.Elapsed.TotalSeconds);
        for (int i = 0; i < 256; i++)
            if (formats[i] > 0) Console.WriteLine("packets that start with {0:x2}: {1}", i, formats[i]);
    }
}
'@

# .NET has its own idea of the current folder, so it gets whole paths.
$whole = { param($path) $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path) }
[ClipReader]::Run((& $whole $Game), (& $whole $List), (& $whole $Out))
