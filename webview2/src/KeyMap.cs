using System;
using System.Windows.Forms;

namespace NightcampViewer
{
    // แปลงปุ่มที่กดเป็นชื่อคำสั่ง (ใช้ได้ทั้งตอนเคอร์เซอร์อยู่ในหน้าเกมและในโปรแกรม)
    public static class KeyMap
    {
        public static string Resolve(Keys keyData)
        {
            Keys key = keyData & Keys.KeyCode;
            bool ctrl = (keyData & Keys.Control) != 0;
            bool shift = (keyData & Keys.Shift) != 0;
            bool alt = (keyData & Keys.Alt) != 0;
            if (alt) return null;
            if (key == Keys.F5) return (ctrl && shift) ? "reload-all" : "reload";
            if (key == Keys.F11) return "fullscreen";
            if (!ctrl) return null;
            if (key == Keys.R) return shift ? "reload-all" : "reload";
            if (key == Keys.Tab) return shift ? "prev" : "next";
            if (key == Keys.Oemplus || key == Keys.Add) return "zoom-in";
            if (shift) return null;
            if (key >= Keys.D1 && key <= Keys.D9) return "focus:" + (int)(key - Keys.D0);
            if (key >= Keys.NumPad1 && key <= Keys.NumPad9) return "focus:" + (int)(key - Keys.NumPad0);
            switch (key)
            {
                case Keys.OemMinus:
                case Keys.Subtract: return "zoom-out";
                case Keys.D0:
                case Keys.NumPad0: return "zoom-reset";
                case Keys.M: return "mute-all";
                case Keys.D: return "toggle-view";
                case Keys.N: return "add";
                case Keys.B: return "toggle-side";
                case Keys.L: return "lab";
            }
            return null;
        }
    }
}
