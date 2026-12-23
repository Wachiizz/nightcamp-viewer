using System;
using System.IO;
using System.Threading;
using System.Windows.Forms;

namespace NightcampViewer
{
    static class Program
    {
        [STAThread]
        static void Main()
        {
            try { Native.SetProcessDPIAware(); } catch (Exception) { }
            string dir = AppDomain.CurrentDomain.BaseDirectory;
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            Environment.SetEnvironmentVariable("PATH", dir + ";" + Path.Combine(dir, "runtimes\\win-x64\\native") + ";" + path);

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate (object s, ThreadExceptionEventArgs e)
            {
                UI.Log("ThreadException: " + e.Exception);
                MessageBox.Show("เกิดข้อผิดพลาด: " + e.Exception.Message + Environment.NewLine + "รายละเอียดอยู่ที่ " + Paths.LogFile, "Nightcamp Viewer");
            };
            UI.Init();

            bool created;
            using (Mutex mx = new Mutex(true, "NightcampViewerWV2Single", out created))
            {
                if (!created)
                {
                    MessageBox.Show("Nightcamp Viewer เปิดอยู่แล้ว", "Nightcamp Viewer");
                    return;
                }
                Application.Run(new MainForm());
            }
        }
    }
}
