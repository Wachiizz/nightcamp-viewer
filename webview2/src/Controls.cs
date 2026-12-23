using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace NightcampViewer
{
    class DblPanel : Panel
    {
        public DblPanel()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
        }
    }

    // ป้ายข้อความวาดเอง (ใช้ในกล่องโต้ตอบ) แสดงผลเหมือนกันทุกเครื่อง
    class Cap : Control
    {
        public Color Fore = UI.Dim;
        public Color Back = UI.Pnl;

        public Cap(string text, float pt, bool bold)
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            TabStop = false;
            Text = text;
            Font = UI.MkFont(pt, bold);
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Back); }

        protected override void OnPaint(PaintEventArgs e)
        {
            UI.Text(e.Graphics, Text, Font, new Rectangle(0, 0, Width, Height), Fore, TextFormatFlags.Left);
        }
    }

    // ปุ่มแบน: ไอคอน และ/หรือ ข้อความ
    class FlatBtn : Control
    {
        public Ic Icon;
        public bool HasIcon;
        public string Label;
        public bool Primary;
        public bool Subtle;
        public bool Danger;
        bool hover, down;

        public FlatBtn()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            TabStop = false;
            Cursor = Cursors.Hand;
            ForeColor = UI.Fg;
            Font = UI.MkFont(8.5f, false);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : UI.Pnl);
        }

        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; down = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Color parentBg = Parent != null ? Parent.BackColor : UI.Pnl;
            Rectangle r = new Rectangle(0, 0, Width - 1, Height - 1);
            Color fill = parentBg;
            bool border = false;
            if (!Enabled) { fill = Subtle ? parentBg : UI.BtnBg; border = !Subtle; }
            else if (Primary) fill = down ? UI.Mix(UI.Accent, Color.Black, 0.2) : (hover ? UI.Mix(UI.Accent, Color.White, 0.15) : UI.Accent);
            else if (hover) fill = UI.BtnHover;
            else if (!Subtle) { fill = UI.BtnBg; border = true; }
            if (fill != parentBg) UI.FillRound(g, r, UI.S(6), fill);
            if (border && !Primary) UI.StrokeRound(g, r, UI.S(6), UI.Ln, 1f);

            Color fg = ForeColor;
            if (Primary) fg = UI.Bg;
            else if (!Enabled) fg = Color.FromArgb(90, 99, 128);
            else if (Danger && hover) fg = UI.Red;

            int isz = UI.S(14);
            bool hasText = !string.IsNullOrEmpty(Label);
            int tw = hasText ? UI.TextW(g, Label, Font) : 0;
            int total = (HasIcon ? isz : 0) + (HasIcon && hasText ? UI.S(6) : 0) + tw;
            int x = (Width - total) / 2;
            if (HasIcon)
            {
                Icons.Draw(g, Icon, new Rectangle(x, (Height - isz) / 2, isz, isz), fg);
                x += isz + (hasText ? UI.S(6) : 0);
            }
            if (hasText) UI.Text(g, Label, Font, new Rectangle(x, 0, Math.Max(1, Width - x), Height), fg, TextFormatFlags.Left);
        }
    }

    // ปุ่มบนแถบซ้ายสุด: ไอคอนด้านบน ข้อความด้านล่าง
    class RailItem : Control
    {
        public Ic Icon;
        public string Label;
        public bool Selected;
        bool hover;

        public RailItem()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            TabStop = false;
            Cursor = Cursors.Hand;
            Font = UI.MkFont(7.75f, false);
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(UI.Rail); }
        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle r = new Rectangle(UI.S(4), 0, Width - UI.S(8), Height - 1);
            if (Selected) UI.FillRound(g, r, UI.S(8), Color.FromArgb(24, 38, 84));
            else if (hover) UI.FillRound(g, r, UI.S(8), UI.Pnl2);
            if (Selected)
            {
                using (SolidBrush b = new SolidBrush(UI.Accent))
                    g.FillRectangle(b, 0, (int)(Height * 0.22), UI.S(3), (int)(Height * 0.56));
            }
            Color c = Selected ? Color.White : (hover ? UI.Fg : UI.Dim);
            int isz = UI.S(20);
            Icons.Draw(g, Icon, new Rectangle((Width - isz) / 2, UI.S(8), isz, isz), c);
            UI.Text(g, Label, Font, new Rectangle(0, UI.S(31), Width, UI.S(16)), c, TextFormatFlags.HorizontalCenter);
        }
    }

    // ตัวเลือกแบบแบ่งจอ (เช่น คอลัมน์ Auto/1/2/3...)
    class SegBar : Control
    {
        public string[] Items = new string[0];
        public int Selected;
        public event EventHandler Changed;
        int hoverIdx = -1;

        public SegBar()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            TabStop = false;
            Cursor = Cursors.Hand;
            Font = UI.MkFont(8f, false);
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Parent != null ? Parent.BackColor : UI.Pnl); }

        int IndexAt(int x)
        {
            if (Items.Length == 0) return -1;
            int i = x * Items.Length / Math.Max(1, Width);
            return Math.Max(0, Math.Min(Items.Length - 1, i));
        }

        protected override void OnMouseMove(MouseEventArgs e) { int i = IndexAt(e.X); if (i != hoverIdx) { hoverIdx = i; Invalidate(); } base.OnMouseMove(e); }
        protected override void OnMouseLeave(EventArgs e) { hoverIdx = -1; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (!Enabled || e.Button != MouseButtons.Left) return;
            int i = IndexAt(e.X);
            if (i >= 0 && i != Selected) { Selected = i; Invalidate(); if (Changed != null) Changed(this, EventArgs.Empty); }
            base.OnMouseDown(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle all = new Rectangle(0, 0, Width - 1, Height - 1);
            UI.FillRound(g, all, UI.S(6), UI.BtnBg);
            UI.StrokeRound(g, all, UI.S(6), UI.Ln, 1f);
            int n = Items.Length;
            if (n == 0) return;
            float sw = (float)(Width - 2) / n;
            for (int i = 0; i < n; i++)
            {
                Rectangle seg = new Rectangle((int)(1 + i * sw) + 1, 2, (int)sw - 1, Height - 5);
                bool sel = i == Selected;
                if (sel) UI.FillRound(g, seg, UI.S(5), Enabled ? UI.AccentBg : UI.Pnl3);
                else if (i == hoverIdx && Enabled) UI.FillRound(g, seg, UI.S(5), UI.BtnHover);
                Color c = !Enabled ? Color.FromArgb(90, 99, 128) : (sel ? UI.Accent : UI.Dim);
                UI.Text(g, Items[i], Font, seg, c, TextFormatFlags.HorizontalCenter);
            }
        }
    }

    // ไทล์เลือกรูปแบบ Grid / Flexible พร้อมภาพตัวอย่าง
    class LayoutTile : Control
    {
        public bool Flex;
        public string Label;
        public bool Selected;
        bool hover;

        public LayoutTile()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            TabStop = false;
            Cursor = Cursors.Hand;
            Font = UI.MkFont(8f, true);
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Parent != null ? Parent.BackColor : UI.Pnl); }
        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle r = new Rectangle(0, 0, Width - 1, Height - 1);
            UI.FillRound(g, r, UI.S(8), hover ? UI.Pnl3 : UI.Pnl2);
            UI.StrokeRound(g, r, UI.S(8), Selected ? UI.Accent : UI.Ln, Selected ? 1.6f : 1f);
            int pad = UI.S(8);
            Rectangle pv = new Rectangle(pad, pad, Width - 2 * pad - 1, Height - UI.S(30));
            Color a = Selected ? Color.FromArgb(186, 203, 255) : Color.FromArgb(108, 123, 160);
            Color big = Selected ? Color.FromArgb(110, 126, 160) : Color.FromArgb(80, 92, 120);
            int gp = UI.S(3);
            if (!Flex)
            {
                int cw = (pv.Width - gp) / 2, ch = (pv.Height - gp) / 2;
                UI.FillRound(g, new Rectangle(pv.X, pv.Y, cw, ch), 2, a);
                UI.FillRound(g, new Rectangle(pv.X + cw + gp, pv.Y, cw, ch), 2, a);
                UI.FillRound(g, new Rectangle(pv.X, pv.Y + ch + gp, cw, ch), 2, a);
                UI.FillRound(g, new Rectangle(pv.X + cw + gp, pv.Y + ch + gp, cw, ch), 2, a);
            }
            else
            {
                int bw = (int)(pv.Width * 0.62), sw = pv.Width - bw - gp, ch = (pv.Height - gp) / 2;
                UI.FillRound(g, new Rectangle(pv.X, pv.Y, bw, pv.Height), 2, big);
                UI.FillRound(g, new Rectangle(pv.X + bw + gp, pv.Y, sw, ch), 2, a);
                UI.FillRound(g, new Rectangle(pv.X + bw + gp, pv.Y + ch + gp, sw, ch), 2, a);
            }
            UI.Text(g, Label, Font, new Rectangle(0, Height - UI.S(20), Width, UI.S(16)), Selected ? UI.Fg : UI.Dim, TextFormatFlags.HorizontalCenter);
        }
    }

    // สถิติ RAM / CPU รวม
    class StatBar : Control
    {
        public double RamMb;
        public double TotalMb = 16384;
        public double Cpu;
        public bool HasData;

        public StatBar()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            Font = UI.MkFont(8.25f, false);
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Parent != null ? Parent.BackColor : UI.Pnl); }

        void Row(Graphics g, int y, string label, string value, double frac, Color color)
        {
            frac = Math.Max(0, Math.Min(1, frac));
            UI.Text(g, label, Font, new Rectangle(UI.S(2), y, UI.S(40), UI.S(18)), UI.Dim, TextFormatFlags.Left);
            UI.Text(g, value, Font, new Rectangle(UI.S(40), y, Width - UI.S(44), UI.S(18)), UI.Fg, TextFormatFlags.Right);
            Rectangle track = new Rectangle(UI.S(2), y + UI.S(20), Width - UI.S(4), UI.S(5));
            UI.FillRound(g, track, UI.S(2), UI.Ln);
            if (frac > 0.005)
            {
                Color c = frac > 0.85 ? UI.Red : (frac > 0.65 ? UI.Amber : color);
                UI.FillRound(g, new Rectangle(track.X, track.Y, Math.Max(UI.S(4), (int)(track.Width * frac)), track.Height), UI.S(2), c);
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Row(g, UI.S(2), "RAM", HasData ? string.Format("{0:N0} MB", RamMb) : "–", HasData ? RamMb / Math.Max(1, TotalMb) : 0, UI.Blue);
            Row(g, UI.S(34), "CPU", HasData ? string.Format("{0:0.0}%", Cpu) : "–", HasData ? Cpu / 100.0 : 0, UI.Accent);
        }
    }

    // ข้อความแจ้งผลลอยบนพื้นที่จอ
    class ToastPanel : DblPanel
    {
        string msg = "";
        bool err;
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();

        public ToastPanel()
        {
            Visible = false;
            BackColor = UI.Bg;
            Font = UI.MkFont(9f, false);
            timer.Interval = 5000;
            timer.Tick += delegate { timer.Stop(); Visible = false; };
        }

        public int WantedWidth(int maxW)
        {
            using (Graphics g = CreateGraphics())
                return Math.Min(maxW, UI.TextW(g, msg, Font) + UI.S(48));
        }

        public void Pop(string text, bool isErr)
        {
            msg = text; err = isErr;
            timer.Stop(); timer.Start();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            try
            {
                if (Width > 4 && Height > 4)
                {
                    using (GraphicsPath p = UI.RoundRect(new Rectangle(0, 0, Width, Height), UI.S(10))) Region = new Region(p);
                }
            }
            catch (Exception) { }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Color bg = err ? Color.FromArgb(58, 24, 30) : Color.FromArgb(14, 42, 36);
            Color line = err ? UI.Red : UI.Green;
            g.Clear(bg);
            using (SolidBrush b = new SolidBrush(line)) g.FillRectangle(b, 0, 0, UI.S(4), Height);
            UI.Text(g, msg, Font, new Rectangle(UI.S(16), 0, Width - UI.S(24), Height), UI.Fg, TextFormatFlags.Left);
        }
    }

    // แถวจอในแถบรายการด้านซ้าย (วาดเองทั้งแถว: ไม่มีคอนโทรลลูก จึงเบาและลื่น)
    class RowPanel : DblPanel
    {
        public string Title = "", Note = "", Status = "", Stats = "";
        public Color StatusColor = UI.Dim, Tint = UI.Blue;
        public int Number;
        public bool IsLab, Active, DropHot;
        public event Action<int> IconClick;               // 0 แก้ไข, 1 เปิด/ปิด, 2 ลบ
        public event MouseEventHandler RowDown, RowMove, RowUp;
        bool hover;
        int hoverIcon = -1, downIcon = -1;
        readonly Ic[] icons = new Ic[] { Ic.Edit, Ic.Power, Ic.Trash };
        readonly string[] tips = new string[] { "แก้ไข / เปลี่ยน URL", "เปิด/ปิดจอ (ไม่ลบ)", "ลบจอ" };
        public ToolTip Tip;

        public RowPanel()
        {
            Cursor = Cursors.Hand;
            Font = UI.MkFont(9.5f, true);
        }

        Rectangle IconRect(int i)
        {
            int sz = UI.S(22), gap = UI.S(2);
            int x = Width - UI.S(8) - (3 - i) * (sz + gap) + gap;
            return new Rectangle(x, UI.S(6), sz, sz);
        }

        int IconAt(Point p)
        {
            if (!(hover || Active)) return -1;
            for (int i = 0; i < 3; i++) if (IconRect(i).Contains(p)) return i;
            return -1;
        }

        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; hoverIcon = -1; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseMove(MouseEventArgs e)
        {
            int h = IconAt(e.Location);
            if (h != hoverIcon)
            {
                hoverIcon = h;
                Invalidate();
                if (Tip != null) Tip.SetToolTip(this, h >= 0 ? tips[h] : "");
            }
            if (RowMove != null && downIcon < 0) RowMove(this, e);
            base.OnMouseMove(e);
        }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                downIcon = IconAt(e.Location);
                if (downIcon < 0 && RowDown != null) RowDown(this, e);
            }
            base.OnMouseDown(e);
        }
        protected override void OnMouseUp(MouseEventArgs e)
        {
            int d = downIcon;
            downIcon = -1;
            if (d >= 0)
            {
                if (IconAt(e.Location) == d && IconClick != null) IconClick(d);
            }
            else if (RowUp != null) RowUp(this, e);
            base.OnMouseUp(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : UI.Pnl);
            Rectangle r = new Rectangle(0, 0, Width - 1, Height - 1);
            Color bg = DropHot ? Color.FromArgb(24, 40, 96) : (Active ? UI.AccentBg : (hover ? UI.Pnl3 : UI.Pnl2));
            UI.FillRound(g, r, UI.S(9), bg);
            if (DropHot) UI.StrokeRound(g, r, UI.S(9), UI.Blue, 2f);
            else if (Active) UI.StrokeRound(g, r, UI.S(9), UI.Accent, 1.2f);

            int bs = UI.S(26);
            Rectangle badge = new Rectangle(UI.S(10), (Height - bs) / 2, bs, bs);
            using (SolidBrush b = new SolidBrush(Tint)) g.FillEllipse(b, badge);
            UI.Text(g, IsLab ? "L" : Number.ToString(), UI.MkFont(8.5f, true), badge, Color.White, TextFormatFlags.HorizontalCenter);

            int x = badge.Right + UI.S(10);
            bool showIcons = hover || Active;
            int right = showIcons ? IconRect(0).X - UI.S(4) : Width - UI.S(10);
            Rectangle l1 = new Rectangle(x, UI.S(6), Math.Max(10, right - x), UI.S(22));
            int tw = UI.TextW(g, Title, Font);
            UI.Text(g, Title, Font, l1, UI.Fg, TextFormatFlags.Left);
            if (!string.IsNullOrEmpty(Note) && tw + UI.S(14) < l1.Width)
            {
                Rectangle nr = new Rectangle(x + tw + UI.S(8), l1.Y, l1.Width - tw - UI.S(8), l1.Height);
                UI.Text(g, Note, UI.MkFont(8f, false), nr, UI.Accent, TextFormatFlags.Left);
            }
            int dot = UI.S(8);
            using (SolidBrush b = new SolidBrush(StatusColor)) g.FillEllipse(b, x, UI.S(36) + (UI.S(18) - dot) / 2, dot, dot);
            string line2 = Status + (string.IsNullOrEmpty(Stats) ? "" : "  ·  " + Stats);
            UI.Text(g, line2, UI.MkFont(8f, false), new Rectangle(x + dot + UI.S(6), UI.S(36), Width - x - dot - UI.S(16), UI.S(18)), UI.Dim, TextFormatFlags.Left);

            if (showIcons)
            {
                for (int i = 0; i < 3; i++)
                {
                    Rectangle ir = IconRect(i);
                    if (i == hoverIcon) UI.FillRound(g, ir, UI.S(5), i == 2 ? Color.FromArgb(70, 30, 36) : UI.BtnHover);
                    Color c = i == hoverIcon ? (i == 2 ? UI.Red : Color.White) : UI.Dim;
                    Icons.Draw(g, icons[i], new Rectangle(ir.X + UI.S(4), ir.Y + UI.S(4), ir.Width - UI.S(8), ir.Height - UI.S(8)), c);
                }
            }
        }
    }

    // แถบหัวของแต่ละจอ: ชื่อ/โน้ต/สถิติ + ปุ่มไอคอน (วาดเองทั้งแถบ)
    class HeaderBar : Control
    {
        class Item
        {
            public string Id;
            public Ic Icon;
            public string Tip;
            public bool IsText;
            public bool Vis;
            public Rectangle R;
            public Item(string id, Ic icon, string tip, bool isText) { Id = id; Icon = icon; Tip = tip; IsText = isText; }
        }

        public string Title = "", Note = "", Stats = "", TimerText = "";
        public int Number;
        public Color Tint = UI.Blue;
        public bool Active, Muted, ShowBuild, HasTimer, IsLab;
        public int Zoom = 100;
        public ToolTip Tip;
        public event Action<string, Rectangle> ItemClick;
        public event MouseEventHandler BarDown, BarMove, BarUp;

        readonly List<Item> items = new List<Item>();
        int hover = -1, down = -1;

        public HeaderBar()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            Font = UI.MkFont(9f, true);
            items.Add(new Item("menu", Ic.Dots, "เมนูจอ", false));
            items.Add(new Item("home", Ic.Home, "กลับไป URL ที่ตั้งไว้", false));
            items.Add(new Item("reload", Ic.Refresh, "รีเฟรช (F5)", false));
            items.Add(new Item("mute", Ic.Speaker, "ปิด/เปิดเสียง", false));
            items.Add(new Item("zin", Ic.Plus, "ซูมเข้า (Ctrl +)", false));
            items.Add(new Item("zoom", Ic.Plus, "คลิกเพื่อรีเซ็ตซูม 100% (Ctrl 0)", true));
            items.Add(new Item("zout", Ic.Minus, "ซูมออก (Ctrl -)", false));
            items.Add(new Item("build", Ic.Send, "ส่งบิลด์ไปห้องแล็บ", false));
        }

        protected override void OnPaintBackground(PaintEventArgs e) { }

        void LayoutItems(out int leftOfIcons)
        {
            int x = Width - UI.S(6);
            int minLeft = UI.S(150);
            int gap = UI.S(2);
            int bw = UI.S(26), tw = UI.S(42), bh = UI.S(24);
            foreach (Item it in items) it.Vis = false;
            for (int i = 0; i < items.Count; i++)
            {
                Item it = items[i];
                if (it.Id == "build" && !ShowBuild) continue;
                if (it.Id == "zin")
                {
                    // กลุ่มซูม (+ / % / -) แสดงพร้อมกันหรือซ่อนพร้อมกัน
                    Item zt = items[i + 1], zo = items[i + 2];
                    int total = bw + gap + tw + gap + bw + gap;
                    if (x - total >= minLeft)
                    {
                        it.R = new Rectangle(x - bw, (Height - bh) / 2, bw, bh); it.Vis = true; x -= bw + gap;
                        zt.R = new Rectangle(x - tw, (Height - bh) / 2, tw, bh); zt.Vis = true; x -= tw + gap;
                        zo.R = new Rectangle(x - bw, (Height - bh) / 2, bw, bh); zo.Vis = true; x -= bw + gap;
                    }
                    i += 2;
                    continue;
                }
                if (x - bw < minLeft) continue;
                it.R = new Rectangle(x - bw, (Height - bh) / 2, bw, bh);
                it.Vis = true;
                x -= bw + gap;
            }
            leftOfIcons = x;
        }

        int ItemAt(Point p)
        {
            int dummy;
            LayoutItems(out dummy);
            for (int i = 0; i < items.Count; i++) if (items[i].Vis && items[i].R.Contains(p)) return i;
            return -1;
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            int h = ItemAt(e.Location);
            if (h != hover)
            {
                hover = h;
                Cursor = h >= 0 ? Cursors.Hand : Cursors.Default;
                Invalidate();
                if (Tip != null) Tip.SetToolTip(this, h >= 0 ? TipFor(items[h]) : "");
            }
            if (down < 0 && BarMove != null) BarMove(this, e);
            base.OnMouseMove(e);
        }
        protected override void OnMouseLeave(EventArgs e) { hover = -1; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                down = ItemAt(e.Location);
                if (down < 0 && BarDown != null) BarDown(this, e);
            }
            base.OnMouseDown(e);
        }
        protected override void OnMouseUp(MouseEventArgs e)
        {
            int d = down;
            down = -1;
            if (d >= 0)
            {
                if (ItemAt(e.Location) == d && ItemClick != null) ItemClick(items[d].Id, items[d].R);
            }
            else if (BarUp != null) BarUp(this, e);
            base.OnMouseUp(e);
        }

        string TipFor(Item it)
        {
            if (it.Id == "mute") return Muted ? "เปิดเสียง" : "ปิดเสียงจอนี้";
            return it.Tip;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Active ? UI.Pnl2 : UI.Pnl);
            int leftIcons;
            LayoutItems(out leftIcons);

            int bs = UI.S(20);
            Rectangle badge = new Rectangle(UI.S(8), (Height - bs) / 2, bs, bs);
            using (SolidBrush b = new SolidBrush(Tint)) g.FillEllipse(b, badge);
            UI.Text(g, IsLab ? "L" : Number.ToString(), UI.MkFont(7.5f, true), badge, Color.White, TextFormatFlags.HorizontalCenter);

            Font small = UI.MkFont(8f, false);
            int x = badge.Right + UI.S(8);
            int rightLimit = leftIcons - UI.S(6);
            int statW = string.IsNullOrEmpty(Stats) ? 0 : UI.TextW(g, Stats, small) + UI.S(6);
            int timerW = HasTimer ? UI.S(16) + UI.TextW(g, TimerText, small) + UI.S(8) : 0;
            int avail = rightLimit - x - statW - timerW;
            bool showMeta = avail >= UI.S(80);
            if (!showMeta) { avail = rightLimit - x; statW = 0; timerW = 0; }
            int tw = UI.TextW(g, Title, Font);
            Rectangle tr = new Rectangle(x, 0, Math.Max(10, Math.Min(tw + 2, avail)), Height);
            UI.Text(g, Title, Font, tr, UI.Fg, TextFormatFlags.Left);
            if (!string.IsNullOrEmpty(Note) && avail - tr.Width > UI.S(40))
            {
                Rectangle nr = new Rectangle(tr.Right + UI.S(6), 0, avail - tr.Width - UI.S(6), Height);
                UI.Text(g, Note, small, nr, UI.Accent, TextFormatFlags.Left);
            }
            int rx = rightLimit;
            if (showMeta && statW > 0)
            {
                rx -= statW;
                UI.Text(g, Stats, small, new Rectangle(rx, 0, statW, Height), UI.Dim, TextFormatFlags.Right);
            }
            if (showMeta && HasTimer)
            {
                rx -= timerW;
                Icons.Draw(g, Ic.Clock, new Rectangle(rx, (Height - UI.S(12)) / 2, UI.S(12), UI.S(12)), UI.Accent);
                UI.Text(g, TimerText, small, new Rectangle(rx + UI.S(16), 0, timerW - UI.S(16), Height), UI.Accent, TextFormatFlags.Left);
            }

            for (int i = 0; i < items.Count; i++)
            {
                Item it = items[i];
                if (!it.Vis) continue;
                bool hv = i == hover;
                if (hv) UI.FillRound(g, it.R, UI.S(5), UI.BtnHover);
                Color c = hv ? Color.White : UI.Dim;
                if (it.Id == "build") c = hv ? Color.White : UI.Accent;
                if (it.Id == "mute" && Muted) c = UI.Red;
                if (it.IsText) UI.Text(g, Zoom + "%", small, it.R, hv ? Color.White : UI.Fg, TextFormatFlags.HorizontalCenter);
                else
                {
                    Ic ic = it.Icon;
                    if (it.Id == "mute" && Muted) ic = Ic.SpeakerOff;
                    int isz = UI.S(14);
                    Icons.Draw(g, ic, new Rectangle(it.R.X + (it.R.Width - isz) / 2, it.R.Y + (it.R.Height - isz) / 2, isz, isz), c);
                }
            }
            using (Pen p = new Pen(Active ? UI.Accent : UI.Ln, 1f)) g.DrawLine(p, 0, Height - 1, Width, Height - 1);
        }
    }
}
