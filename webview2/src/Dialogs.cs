using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace NightcampViewer
{
    static class DarkTitle
    {
        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);

        public static void Apply(Form f)
        {
            try
            {
                int on = 1;
                DwmSetWindowAttribute(f.Handle, 20, ref on, 4);   // ชื่อหน้าต่างโทนมืด (Windows 10 1903+ / 11)
                DwmSetWindowAttribute(f.Handle, 19, ref on, 4);
            }
            catch (Exception) { }
        }
    }

    class Swatch : Control
    {
        public string Value = "";
        public bool Selected;

        public Swatch()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            SetStyle(ControlStyles.Selectable, false);
            Cursor = Cursors.Hand;
            TabStop = false;
        }

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Parent != null ? Parent.BackColor : UI.Pnl); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle r = new Rectangle(UI.S(3), UI.S(3), Width - UI.S(7), Height - UI.S(7));
            if (Value == "")
            {
                using (Pen p = new Pen(UI.Dim, 1.4f)) { g.DrawEllipse(p, r); g.DrawLine(p, r.X + 3, r.Bottom - 3, r.Right - 3, r.Y + 3); }
            }
            else using (SolidBrush b = new SolidBrush(UI.ParseColor(Value, UI.Blue))) g.FillEllipse(b, r);
            if (Selected)
            {
                Rectangle o = new Rectangle(1, 1, Width - 3, Height - 3);
                using (Pen p = new Pen(Color.White, 2f)) g.DrawEllipse(p, o);
            }
        }
    }

    // กล่องแก้ไขจอ: ชื่อ / URL / โน้ต / ป้ายสี / รีเฟรชอัตโนมัติ + ปุ่มล้างข้อมูล และลบ
    class EditDialog : Form
    {
        public string Action = "cancel";   // save | delete | clear | cancel
        public string NameValue = "";
        public string UrlValue = "";
        public string NoteValue = "";
        public string ColorValue = "";
        public int ReloadValue;

        TextBox tName, tUrl, tNote;
        ComboBox cbReload;
        readonly List<Swatch> swatches = new List<Swatch>();
        static readonly string[] Palette = new string[] { "", "#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899" };
        static readonly int[] ReloadSteps = new int[] { 0, 5, 10, 15, 30, 60, 120 };

        public EditDialog(Pane p, bool isNew, bool canDelete)
        {
            Text = isNew ? "จอใหม่" : "ตั้งค่าจอ";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            StartPosition = FormStartPosition.CenterParent;
            MaximizeBox = false; MinimizeBox = false; ShowInTaskbar = false;
            BackColor = UI.Pnl; ForeColor = UI.Fg;
            Font = UI.MkFont(9f, false);
            ClientSize = new Size(UI.S(480), UI.S(436));

            int x = UI.S(20), w = UI.S(440), y = UI.S(16);
            tName = AddField("ชื่อจอ", p.Name, ref y, x, w);
            tUrl = AddField("URL", p.Url, ref y, x, w);
            tNote = AddField("โน้ตสั้นๆ (เช่น ชื่อตัวละคร)", p.Note, ref y, x, w);
            tNote.MaxLength = 40;

            Cap lc = new Cap("ป้ายสี", 8.5f, false);
            lc.SetBounds(x, y, w, UI.S(18)); Controls.Add(lc); y += UI.S(22);
            ColorValue = p.Color ?? "";
            int sx = x;
            foreach (string c in Palette)
            {
                Swatch s = new Swatch();
                s.Value = c;
                s.Size = new Size(UI.S(30), UI.S(30));
                s.Location = new Point(sx, y);
                s.Click += OnSwatch;
                swatches.Add(s);
                Controls.Add(s);
                sx += UI.S(34);
            }
            RefreshSwatches();
            y += UI.S(42);

            Cap lr = new Cap("รีเฟรชหน้าเว็บอัตโนมัติ (ใช้กับเว็บที่ค้างหรือหลุดบ่อย — เกมอาจหลุดตอนรีเฟรช)", 8.5f, false);
            lr.SetBounds(x, y, w, UI.S(18)); Controls.Add(lr); y += UI.S(22);
            cbReload = new ComboBox();
            cbReload.DropDownStyle = ComboBoxStyle.DropDownList;
            cbReload.FlatStyle = FlatStyle.Flat;
            cbReload.BackColor = UI.BtnBg; cbReload.ForeColor = UI.Fg;
            cbReload.Items.AddRange(new object[] { "ปิด", "ทุก 5 นาที", "ทุก 10 นาที", "ทุก 15 นาที", "ทุก 30 นาที", "ทุก 1 ชั่วโมง", "ทุก 2 ชั่วโมง" });
            int idx = Array.IndexOf(ReloadSteps, p.ReloadMin);
            cbReload.SelectedIndex = idx < 0 ? 0 : idx;
            cbReload.SetBounds(x, y, UI.S(200), UI.S(26));
            Controls.Add(cbReload);
            y += UI.S(46);

            FlatBtn bClear = new FlatBtn();
            bClear.Label = "ล้างข้อมูลเว็บของจอนี้ (ล็อกอิน/คุกกี้/แคช)";
            bClear.SetBounds(x, y, w, UI.S(32));
            bClear.Click += delegate { Collect(); Action = "clear"; DialogResult = DialogResult.OK; };
            Controls.Add(bClear);
            y += UI.S(46);

            FlatBtn bDel = new FlatBtn();
            bDel.Label = "ลบจอ"; bDel.Danger = true; bDel.ForeColor = UI.Red;
            bDel.SetBounds(x, y, UI.S(96), UI.S(34));
            bDel.Enabled = canDelete;
            bDel.Click += delegate { Collect(); Action = "delete"; DialogResult = DialogResult.OK; };
            Controls.Add(bDel);

            FlatBtn bOk = new FlatBtn();
            bOk.Label = "บันทึก"; bOk.Primary = true;
            bOk.SetBounds(x + w - UI.S(100), y, UI.S(100), UI.S(34));
            bOk.Click += delegate { Collect(); Action = "save"; DialogResult = DialogResult.OK; };
            Controls.Add(bOk);

            FlatBtn bCancel = new FlatBtn();
            bCancel.Label = "ยกเลิก";
            bCancel.SetBounds(x + w - UI.S(208), y, UI.S(100), UI.S(34));
            bCancel.Click += delegate { Action = "cancel"; DialogResult = DialogResult.Cancel; };
            Controls.Add(bCancel);

            AcceptButton = null;
            CancelButton = null;
            KeyPreview = true;
            KeyDown += delegate (object s, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Escape) { Action = "cancel"; DialogResult = DialogResult.Cancel; }
                else if (e.KeyCode == Keys.Enter && !(ActiveControl is ComboBox)) { Collect(); Action = "save"; DialogResult = DialogResult.OK; e.SuppressKeyPress = true; }
            };
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            DarkTitle.Apply(this);
        }

        TextBox AddField(string label, string value, ref int y, int x, int w)
        {
            Cap l = new Cap(label, 8.5f, false);
            l.SetBounds(x, y, w, UI.S(18));
            Controls.Add(l);
            y += UI.S(20);
            TextBox t = new TextBox();
            t.Text = value ?? "";
            t.BackColor = UI.BtnBg; t.ForeColor = UI.Fg; t.BorderStyle = BorderStyle.FixedSingle;
            t.SetBounds(x, y, w, UI.S(26));
            Controls.Add(t);
            y += UI.S(40);
            return t;
        }

        void OnSwatch(object sender, EventArgs e)
        {
            ColorValue = ((Swatch)sender).Value;
            RefreshSwatches();
        }

        void RefreshSwatches()
        {
            foreach (Swatch s in swatches) { s.Selected = s.Value == ColorValue; s.Invalidate(); }
        }

        void Collect()
        {
            NameValue = tName.Text.Trim();
            UrlValue = tUrl.Text.Trim();
            NoteValue = tNote.Text.Trim();
            ReloadValue = ReloadSteps[Math.Max(0, cbReload.SelectedIndex)];
        }
    }

    // กล่องถามข้อความสั้นๆ
    static class Prompt
    {
        public static string Ask(IWin32Window owner, string title, string label, string initial)
        {
            Form f = new Form();
            f.Text = title;
            f.FormBorderStyle = FormBorderStyle.FixedDialog;
            f.StartPosition = FormStartPosition.CenterParent;
            f.MaximizeBox = false; f.MinimizeBox = false; f.ShowInTaskbar = false;
            f.BackColor = UI.Pnl; f.ForeColor = UI.Fg; f.Font = UI.MkFont(9f, false);
            f.ClientSize = new Size(UI.S(540), UI.S(140));
            f.HandleCreated += delegate { DarkTitle.Apply(f); };
            Cap l = new Cap(label, 8.5f, false);
            l.SetBounds(UI.S(20), UI.S(16), UI.S(500), UI.S(20));
            f.Controls.Add(l);
            TextBox t = new TextBox();
            t.Text = initial ?? "";
            t.BackColor = UI.BtnBg; t.ForeColor = UI.Fg; t.BorderStyle = BorderStyle.FixedSingle;
            t.SetBounds(UI.S(20), UI.S(42), UI.S(500), UI.S(26));
            f.Controls.Add(t);
            FlatBtn ok = new FlatBtn();
            ok.Label = "ตกลง"; ok.Primary = true;
            ok.SetBounds(UI.S(420), UI.S(90), UI.S(100), UI.S(34));
            ok.Click += delegate { f.DialogResult = DialogResult.OK; };
            f.Controls.Add(ok);
            FlatBtn cancel = new FlatBtn();
            cancel.Label = "ยกเลิก";
            cancel.SetBounds(UI.S(312), UI.S(90), UI.S(100), UI.S(34));
            cancel.Click += delegate { f.DialogResult = DialogResult.Cancel; };
            f.Controls.Add(cancel);
            f.AcceptButton = null; f.CancelButton = null;
            f.KeyPreview = true;
            f.KeyDown += delegate (object s, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Escape) f.DialogResult = DialogResult.Cancel;
                else if (e.KeyCode == Keys.Enter) { f.DialogResult = DialogResult.OK; e.SuppressKeyPress = true; }
            };
            string result = null;
            if (f.ShowDialog(owner) == DialogResult.OK) result = t.Text.Trim();
            f.Dispose();
            return result;
        }
    }
}
