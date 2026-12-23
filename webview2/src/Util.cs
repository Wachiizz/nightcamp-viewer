using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace NightcampViewer
{
    static class Native
    {
        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] public static extern IntPtr GetFocus();
        [DllImport("user32.dll")] public static extern bool IsChild(IntPtr parent, IntPtr child);

        [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint pid);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool Process32First(IntPtr h, ref PROCESSENTRY32 e);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool Process32Next(IntPtr h, ref PROCESSENTRY32 e);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX m);
        [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
        [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetProcessTimes(IntPtr h, out long creation, out long exit, out long kernel, out long user);
        [DllImport("kernel32.dll", EntryPoint = "K32GetProcessMemoryInfo", SetLastError = true)] static extern bool GetProcessMemoryInfo(IntPtr h, ref PROCESS_MEMORY_COUNTERS c, uint size);

        [StructLayout(LayoutKind.Sequential)]
        struct PROCESS_MEMORY_COUNTERS
        {
            public uint cb;
            public uint PageFaultCount;
            public UIntPtr PeakWorkingSetSize;
            public UIntPtr WorkingSetSize;
            public UIntPtr QuotaPeakPagedPoolUsage;
            public UIntPtr QuotaPagedPoolUsage;
            public UIntPtr QuotaPeakNonPagedPoolUsage;
            public UIntPtr QuotaNonPagedPoolUsage;
            public UIntPtr PagefileUsage;
            public UIntPtr PeakPagefileUsage;
        }

        // อ่าน RAM (working set) และเวลา CPU สะสมของ process ด้วยสิทธิ์ขั้นต่ำ (PROCESS_QUERY_LIMITED_INFORMATION)
        public static bool ReadProc(uint pid, out double ramMb, out double cpuSec, out string err)
        {
            ramMb = 0; cpuSec = 0; err = null;
            IntPtr h = OpenProcess(0x1000, false, pid);
            if (h == IntPtr.Zero) h = OpenProcess(0x0410, false, pid);
            if (h == IntPtr.Zero) { err = "OpenProcess pid " + pid + " error " + Marshal.GetLastWin32Error(); return false; }
            try
            {
                bool ok = false;
                PROCESS_MEMORY_COUNTERS pmc = new PROCESS_MEMORY_COUNTERS();
                pmc.cb = (uint)Marshal.SizeOf(typeof(PROCESS_MEMORY_COUNTERS));
                if (GetProcessMemoryInfo(h, ref pmc, pmc.cb)) { ramMb = pmc.WorkingSetSize.ToUInt64() / 1048576.0; ok = true; }
                else err = "GetProcessMemoryInfo pid " + pid + " error " + Marshal.GetLastWin32Error();
                long c, e, k, u;
                if (GetProcessTimes(h, out c, out e, out k, out u)) { cpuSec = (k + u) / 10000000.0; ok = true; }
                else if (err == null) err = "GetProcessTimes pid " + pid + " error " + Marshal.GetLastWin32Error();
                return ok;
            }
            finally { CloseHandle(h); }
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct PROCESSENTRY32
        {
            public uint dwSize;
            public uint cntUsage;
            public uint th32ProcessID;
            public IntPtr th32DefaultHeapID;
            public uint th32ModuleID;
            public uint cntThreads;
            public uint th32ParentProcessID;
            public int pcPriClassBase;
            public uint dwFlags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szExeFile;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct MEMORYSTATUSEX
        {
            public uint dwLength;
            public uint dwMemoryLoad;
            public ulong ullTotalPhys;
            public ulong ullAvailPhys;
            public ulong ullTotalPageFile;
            public ulong ullAvailPageFile;
            public ulong ullTotalVirtual;
            public ulong ullAvailVirtual;
            public ulong ullAvailExtendedVirtual;
        }

        // pid -> parent pid ของทุก process (เร็วกว่า WMI มาก)
        public static Dictionary<uint, uint> ParentMap()
        {
            Dictionary<uint, uint> map = new Dictionary<uint, uint>();
            IntPtr snap = CreateToolhelp32Snapshot(2, 0);
            if (snap == IntPtr.Zero || snap == new IntPtr(-1)) return map;
            try
            {
                PROCESSENTRY32 e = new PROCESSENTRY32();
                e.dwSize = (uint)Marshal.SizeOf(typeof(PROCESSENTRY32));
                if (Process32First(snap, ref e))
                {
                    do { map[e.th32ProcessID] = e.th32ParentProcessID; }
                    while (Process32Next(snap, ref e));
                }
            }
            finally { CloseHandle(snap); }
            return map;
        }

        public static double TotalPhysMb()
        {
            try
            {
                MEMORYSTATUSEX m = new MEMORYSTATUSEX();
                m.dwLength = (uint)Marshal.SizeOf(typeof(MEMORYSTATUSEX));
                if (GlobalMemoryStatusEx(ref m)) return m.ullTotalPhys / 1048576.0;
            }
            catch (Exception) { }
            return 16384;
        }
    }

    static class Paths
    {
        public static readonly string Root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "NightcampViewerWV2");
        public static readonly string StateFile = Path.Combine(Root, "state.json");
        public static readonly string Profiles = Path.Combine(Root, "profiles");
        public static readonly string LogFile = Path.Combine(Root, "error.log");
    }

    static class UI
    {
        public static float Scale = 1f;
        public static string FontName = "Tahoma";

        public static readonly Color Bg = Color.FromArgb(5, 7, 12);
        public static readonly Color Rail = Color.FromArgb(9, 13, 23);
        public static readonly Color Pnl = Color.FromArgb(11, 16, 28);
        public static readonly Color Pnl2 = Color.FromArgb(19, 26, 42);
        public static readonly Color Pnl3 = Color.FromArgb(29, 39, 61);
        public static readonly Color Ln = Color.FromArgb(27, 34, 51);
        public static readonly Color Fg = Color.FromArgb(244, 246, 251);
        public static readonly Color Dim = Color.FromArgb(143, 152, 171);
        public static readonly Color Accent = Color.FromArgb(175, 196, 255);
        public static readonly Color AccentBg = Color.FromArgb(28, 38, 64);
        public static readonly Color Blue = Color.FromArgb(157, 200, 255);
        public static readonly Color Green = Color.FromArgb(130, 226, 185);
        public static readonly Color Red = Color.FromArgb(255, 139, 158);
        public static readonly Color Amber = Color.FromArgb(255, 207, 138);
        public static readonly Color BtnBg = Color.FromArgb(19, 26, 42);
        public static readonly Color BtnHover = Color.FromArgb(30, 42, 66);

        public static void Init()
        {
            using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) { Scale = g.DpiX / 96f; }
            string[] pref = new string[] { "Segoe UI", "Leelawadee UI", "Tahoma" };
            try
            {
                using (InstalledFontCollection c = new InstalledFontCollection())
                {
                    foreach (string want in pref)
                    {
                        bool found = false;
                        foreach (FontFamily f in c.Families) { if (f.Name == want) { found = true; break; } }
                        if (found) { FontName = want; return; }
                    }
                }
            }
            catch (Exception) { }
        }

        public static int S(int px) { return (int)Math.Round(px * Scale); }

        public static Font MkFont(float pt, bool bold)
        {
            return new Font(FontName, pt, bold ? FontStyle.Bold : FontStyle.Regular);
        }

        public static GraphicsPath RoundRect(Rectangle r, int radius)
        {
            GraphicsPath p = new GraphicsPath();
            int d = Math.Max(1, radius * 2);
            if (d > r.Width) d = r.Width;
            if (d > r.Height) d = r.Height;
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d - 1, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d - 1, r.Bottom - d - 1, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d - 1, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static void FillRound(Graphics g, Rectangle r, int radius, Color c)
        {
            if (r.Width < 2 || r.Height < 2) return;
            using (GraphicsPath p = RoundRect(r, radius)) using (SolidBrush b = new SolidBrush(c)) g.FillPath(b, p);
        }

        public static void StrokeRound(Graphics g, Rectangle r, int radius, Color c, float w)
        {
            if (r.Width < 2 || r.Height < 2) return;
            using (GraphicsPath p = RoundRect(r, radius)) using (Pen pen = new Pen(c, w)) g.DrawPath(pen, p);
        }

        public static void Text(Graphics g, string text, Font f, Rectangle r, Color c, TextFormatFlags extra)
        {
            if (string.IsNullOrEmpty(text) || r.Width < 4 || r.Height < 4) return;
            TextRenderer.DrawText(g, text, f, r, c,
                TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix | TextFormatFlags.VerticalCenter | extra);
        }

        public static int TextW(Graphics g, string text, Font f)
        {
            if (string.IsNullOrEmpty(text)) return 0;
            return TextRenderer.MeasureText(g, text, f, new Size(10000, 100), TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix).Width;
        }

        public static Color Mix(Color a, Color b, double t)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * t), (int)(a.G + (b.G - a.G) * t), (int)(a.B + (b.B - a.B) * t));
        }

        public static Color ParseColor(string html, Color fallback)
        {
            if (string.IsNullOrEmpty(html)) return fallback;
            try { return ColorTranslator.FromHtml(html); } catch (Exception) { return fallback; }
        }

        public static Label Lbl(string text, float pt, bool bold, Color color)
        {
            Label l = new Label();
            l.Text = text;
            l.Font = MkFont(pt, bold);
            l.ForeColor = color;
            l.BackColor = Color.Transparent;
            l.AutoSize = false;
            l.AutoEllipsis = true;
            l.TextAlign = ContentAlignment.MiddleLeft;
            return l;
        }

        public static void Log(string msg)
        {
            try
            {
                Directory.CreateDirectory(Paths.Root);
                File.AppendAllText(Paths.LogFile, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + msg + Environment.NewLine);
            }
            catch (Exception) { }
        }
    }
}
