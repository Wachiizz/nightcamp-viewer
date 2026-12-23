using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

namespace NightcampViewer
{
    class ItemRow
    {
        public RowPanel Pnl;
        public PaneView View;
    }

    class Split : DblPanel
    {
        public char Axis;
        public int K;
        public int A0;
        public int A1;
    }

    // ป้ายชื่อที่ลอยตามเมาส์ตอนลากสลับจอ
    class GhostPanel : DblPanel
    {
        public string Caption = "";
        public GhostPanel() { Visible = false; Font = UI.MkFont(9f, true); }
        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            g.Clear(UI.Bg);
            Rectangle r = new Rectangle(0, 0, Width - 1, Height - 1);
            UI.FillRound(g, r, UI.S(10), Color.FromArgb(30, 52, 120));
            UI.StrokeRound(g, r, UI.S(10), UI.Blue, 1.5f);
            UI.Text(g, Caption, Font, new Rectangle(UI.S(12), 0, Width - UI.S(20), Height), Color.White, TextFormatFlags.Left);
        }
        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            try { if (Width > 4 && Height > 4) using (System.Drawing.Drawing2D.GraphicsPath p = UI.RoundRect(new Rectangle(0, 0, Width, Height), UI.S(10))) Region = new Region(p); } catch (Exception) { }
        }
    }

    class MainForm : Form
    {
        public const string Version = "0.4.2";
        public readonly ToolTip Tip = new ToolTip();

        AppState St;
        readonly List<PaneView> Views = new List<PaneView>();
        readonly List<ItemRow> Rows = new List<ItemRow>();
        readonly List<Split> Splits = new List<Split>();
        Plan curPlan;
        string splitSig = "";
        List<PaneView> curMains = new List<PaneView>();
        Split dragSplit;
        Point dragStart;
        double dragA, dragB, dragPpf;
        int lastPlaceTick;
        bool uiReady, updatingUi;

        // ลากสลับจอ
        PaneView dragSrc, dragHot;
        bool dragging;
        Point dragOrigin;
        GhostPanel ghost;

        DblPanel rail, side, sideSplit, stage, listPanel;
        PictureBox logo;
        Label brand, lblTitle, lblOnline, lblCols;
        RailItem riGrid, riSingle, riLab, riSide, riMute, riMenu;
        FlatBtn bAdd, bReloadAll, bReset;
        LayoutTile tileGrid, tileFlex;
        SegBar segCols;
        StatBar statBar;
        ToastPanel toast;
        ContextMenuStrip mainMenu;
        System.Windows.Forms.Timer focusTimer, statTimer, reloadTimer;
        bool sideDrag;
        int sideDragX, sideDragW;
        readonly StatSampler sampler = new StatSampler();
        bool statBusy, statErrLogged;
        StatResult lastStat;
        string statLastError, statSkip = "";
        int statTicks, statApplied;
        bool fullScreen;
        FormWindowState prevState;
        FormBorderStyle prevStyle;

        // =====================================================================
        public MainForm()
        {
            Text = "Nightcamp Viewer";
            BackColor = UI.Bg;
            ForeColor = UI.Fg;
            Font = UI.MkFont(9f, false);
            DoubleBuffered = true;
            MinimumSize = new Size(UI.S(920), UI.S(580));
            Tip.InitialDelay = 350;
            Tip.ReshowDelay = 100;
            Tip.ShowAlways = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            LoadState();
            BuildUi();
            ApplyWindowBounds();
            BuildViews(false);
            uiReady = true;

            Resize += delegate { LayoutAll(); };
            Shown += delegate
            {
                LayoutAll();
                foreach (PaneView v in Views) if (!v.P.IsLab) v.Start();
                RefreshHeaders();
                UpdateList();
                System.Windows.Forms.Timer updateTimer = new System.Windows.Forms.Timer();
                updateTimer.Interval = 3500;
                updateTimer.Tick += async delegate
                {
                    updateTimer.Stop();
                    updateTimer.Dispose();
                    await Task.Delay(300);
                    Updater.Check(this, true);
                };
                updateTimer.Start();
            };
            FormClosing += delegate { SaveState(); };

            focusTimer = new System.Windows.Forms.Timer(); focusTimer.Interval = 250; focusTimer.Tick += FocusTick; focusTimer.Start();
            statTimer = new System.Windows.Forms.Timer(); statTimer.Interval = 2000; statTimer.Tick += StatsTick; statTimer.Start();
            reloadTimer = new System.Windows.Forms.Timer(); reloadTimer.Interval = 15000; reloadTimer.Tick += delegate { foreach (PaneView v in Views) v.ReloadTick(); }; reloadTimer.Start();

            statBar.TotalMb = Native.TotalPhysMb();
            LayoutAll();
            RefreshHeaders();
            RebuildList();
            UpdateRail();
            UpdateActive();
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            DarkTitle.Apply(this);
        }

        // ---------- สถานะ / ไฟล์ ----------
        void LoadState()
        {
            St = null;
            try
            {
                Directory.CreateDirectory(Paths.Root);
                Directory.CreateDirectory(Paths.Profiles);
                if (File.Exists(Paths.StateFile))
                {
                    JavaScriptSerializer js = new JavaScriptSerializer();
                    js.MaxJsonLength = int.MaxValue;
                    St = js.Deserialize<AppState>(File.ReadAllText(Paths.StateFile, Encoding.UTF8));
                }
            }
            catch (Exception ex) { UI.Log("load state: " + ex); St = null; }
            if (St == null || St.Panes == null || St.Panes.Count == 0)
            {
                St = new AppState();
                for (int i = 0; i < 2; i++)
                {
                    Pane p = new Pane();
                    p.Id = Ids.New();
                    p.Name = i == 0 ? "Main" : "Alt";
                    St.Panes.Add(p);
                }
            }
            Normalize();
        }

        void Normalize()
        {
            if (St.Sizes == null) St.Sizes = new Dictionary<string, SizeSet>();
            HashSet<string> seen = new HashSet<string>();
            foreach (Pane p in St.Panes)
            {
                if (!Ids.Valid(p.Id) || seen.Contains(p.Id)) p.Id = Ids.New();
                seen.Add(p.Id);
                if (string.IsNullOrEmpty(p.Name)) p.Name = "จอ";
                if (string.IsNullOrEmpty(p.Url)) p.Url = "https://play.nightcamp.app/";
                p.Zoom = Math.Max(25, Math.Min(300, p.Zoom));
                if (p.Note == null) p.Note = "";
                if (p.Color == null) p.Color = "";
            }
            if (St.Layout != "flex") St.Layout = "grid";
            if (St.Mode != "single") St.Mode = "grid";
            St.PrevMode = "grid";
            if (St.SideW < 200 || St.SideW > 460) St.SideW = 264;
            if (string.IsNullOrEmpty(St.Cols)) St.Cols = "auto";
            if (string.IsNullOrEmpty(St.LabUrl)) St.LabUrl = AppState.DefaultLab;
            Pane act = FindPane(St.Active);
            if (act == null || act.IsLab)
            {
                Pane f = St.Panes.FirstOrDefault(x => !x.IsLab);
                St.Active = f != null ? f.Id : "";
            }
            if (FindPane(St.LastMain) == null) St.LastMain = St.Active;
        }

        public void SaveState()
        {
            try
            {
                Directory.CreateDirectory(Paths.Root);
                St.WinMax = WindowState == FormWindowState.Maximized;
                if (WindowState == FormWindowState.Normal && !fullScreen) { St.WinX = Left; St.WinY = Top; St.WinW = Width; St.WinH = Height; }
                JavaScriptSerializer js = new JavaScriptSerializer();
                js.MaxJsonLength = int.MaxValue;
                File.WriteAllText(Paths.StateFile, js.Serialize(St), Encoding.UTF8);
            }
            catch (Exception ex) { UI.Log("save state: " + ex); }
        }

        void ApplyWindowBounds()
        {
            int w = St.WinW >= 900 ? St.WinW : UI.S(1500);
            int h = St.WinH >= 560 ? St.WinH : UI.S(900);
            Rectangle r = new Rectangle(St.WinX, St.WinY, w, h);
            bool onScreen = St.WinX > -30000 && Screen.AllScreens.Any(sc => sc.WorkingArea.IntersectsWith(r));
            if (St.WinX >= 0 && St.WinY >= 0 && onScreen)
            {
                StartPosition = FormStartPosition.Manual;
                Bounds = r;
            }
            else
            {
                StartPosition = FormStartPosition.CenterScreen;
                Size = new Size(w, h);
            }
            if (St.WinMax) WindowState = FormWindowState.Maximized;
        }

        Pane FindPane(string id)
        {
            if (string.IsNullOrEmpty(id)) return null;
            return St.Panes.FirstOrDefault(p => p.Id == id);
        }

        PaneView ViewOf(string id)
        {
            if (string.IsNullOrEmpty(id)) return null;
            return Views.FirstOrDefault(v => v.P.Id == id);
        }

        // ---------- สร้างหน้าจอ ----------
        RailItem MkRail(Ic icon, string label, string tip)
        {
            RailItem r = new RailItem();
            r.Icon = icon; r.Label = label;
            Tip.SetToolTip(r, tip);
            rail.Controls.Add(r);
            return r;
        }

        void BuildUi()
        {
            rail = new DblPanel(); rail.BackColor = UI.Rail;
            side = new DblPanel(); side.BackColor = UI.Pnl;
            sideSplit = new DblPanel(); sideSplit.BackColor = UI.Bg; sideSplit.Cursor = Cursors.VSplit;
            stage = new DblPanel(); stage.BackColor = UI.Bg;
            ghost = new GhostPanel();
            Controls.Add(stage);
            Controls.Add(sideSplit);
            Controls.Add(side);
            Controls.Add(rail);
            Controls.Add(ghost);

            // ---- แถบเมนูซ้ายสุด ----
            logo = new PictureBox();
            logo.SizeMode = PictureBoxSizeMode.Zoom;
            logo.BackColor = UI.Rail;
            try
            {
                string ip = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "icon.png");
                if (File.Exists(ip)) logo.Image = Image.FromFile(ip);
            }
            catch (Exception) { }
            brand = UI.Lbl("Nightcamp", 7.75f, true, UI.Accent);
            brand.TextAlign = ContentAlignment.MiddleCenter;
            rail.Controls.Add(logo);
            rail.Controls.Add(brand);
            riGrid = MkRail(Ic.Grid, "ตาราง", "แสดงทุกจอ (Ctrl+D สลับตาราง/เดี่ยว)");
            riSingle = MkRail(Ic.Single, "เดี่ยว", "แสดงเฉพาะจอที่เลือก");
            riLab = MkRail(Ic.Flask, "แล็บ", "ห้องแล็บ: ดูเต็มจอแยกจากตาราง กดซ้ำเพื่อกลับ (Ctrl+L)");
            riSide = MkRail(Ic.Sidebar, "แถบ", "ซ่อน/แสดงแถบด้านซ้าย (Ctrl+B)");
            riMute = MkRail(Ic.Speaker, "เสียง", "ปิด/เปิดเสียงทุกจอ (Ctrl+M)");
            riMenu = MkRail(Ic.Menu, "เมนู", "นำเข้า/สำรองค่า คีย์ลัด ตั้งลิงก์ห้องแล็บ");
            riGrid.Click += delegate { SetMode("grid"); };
            riSingle.Click += delegate { SetMode("single"); };
            riLab.Click += delegate { RunAction("lab"); };
            riSide.Click += delegate { RunAction("toggle-side"); };
            riMute.Click += delegate { RunAction("mute-all"); };

            // ---- เมนู ----
            mainMenu = new ContextMenuStrip();
            mainMenu.Items.Add("นำเข้าค่าจาก Nightcamp Viewer รุ่นเดิม (.json)...", null, delegate { ImportOld(); });
            mainMenu.Items.Add("สำรองค่าเป็นไฟล์ (.json)...", null, delegate { ExportState(); });
            mainMenu.Items.Add("ตั้งลิงก์ห้องแล็บ...", null, delegate { SetLabUrl(); });
            mainMenu.Items.Add("คีย์ลัดทั้งหมด", null, delegate { ShowKeys(); });
            mainMenu.Items.Add("ตรวจสถิติ RAM/CPU และห้องแล็บ (วินิจฉัย)", null, delegate { ShowStatsDiag(); });
            mainMenu.Items.Add("ตรวจสอบอัปเดต...", null, delegate { Updater.Check(this, false); });
            mainMenu.Items.Add("เปิดโฟลเดอร์ข้อมูล", null, delegate { try { Process.Start(Paths.Root); } catch (Exception) { } });
            mainMenu.Items.Add(new ToolStripSeparator());
            mainMenu.Items.Add("เกี่ยวกับ", null, delegate { About(); });
            mainMenu.Items.Add("ออกจากโปรแกรม", null, delegate { Close(); });
            riMenu.Click += delegate { mainMenu.Show(riMenu, new Point(riMenu.Width, 0)); };

            // ---- แถบรายการจอ ----
            lblTitle = UI.Lbl("จอทั้งหมด", 11f, true, UI.Fg);
            lblOnline = UI.Lbl("0/0 ออนไลน์", 8.5f, false, UI.Dim);
            lblOnline.TextAlign = ContentAlignment.MiddleRight;
            listPanel = new DblPanel();
            listPanel.BackColor = UI.Pnl;
            listPanel.AutoScroll = true;
            bAdd = new FlatBtn(); bAdd.Label = "เพิ่มจอ"; bAdd.Icon = Ic.Plus; bAdd.HasIcon = true; bAdd.Primary = true;
            bReloadAll = new FlatBtn(); bReloadAll.Label = "รีเฟรชทั้งหมด"; bReloadAll.Icon = Ic.Refresh; bReloadAll.HasIcon = true;
            tileGrid = new LayoutTile(); tileGrid.Label = "Grid"; tileGrid.Flex = false;
            tileFlex = new LayoutTile(); tileFlex.Label = "Flexible"; tileFlex.Flex = true;
            lblCols = UI.Lbl("คอลัมน์", 8.5f, false, UI.Dim);
            segCols = new SegBar(); segCols.Items = new string[] { "Auto", "1", "2", "3", "4", "5" };
            bReset = new FlatBtn(); bReset.Label = "รีเซ็ตขนาดจอ"; bReset.Subtle = false;
            statBar = new StatBar();
            side.Controls.Add(lblTitle);
            side.Controls.Add(lblOnline);
            side.Controls.Add(listPanel);
            side.Controls.Add(bAdd);
            side.Controls.Add(bReloadAll);
            side.Controls.Add(tileGrid);
            side.Controls.Add(tileFlex);
            side.Controls.Add(lblCols);
            side.Controls.Add(segCols);
            side.Controls.Add(bReset);
            side.Controls.Add(statBar);
            Tip.SetToolTip(bReset, "หรือดับเบิลคลิกที่เส้นแบ่งจอ");
            Tip.SetToolTip(bReloadAll, "รีเฟรชทุกจอ (Ctrl+Shift+R)");
            Tip.SetToolTip(bAdd, "เพิ่มจอใหม่ (Ctrl+N)");

            bAdd.Click += delegate { AddPane(); };
            bReloadAll.Click += delegate { RunAction("reload-all"); };
            tileGrid.Click += delegate { SetLayout("grid"); };
            tileFlex.Click += delegate { SetLayout("flex"); };
            bReset.Click += delegate { ResetSizes(); };
            segCols.Changed += delegate
            {
                if (updatingUi) return;
                St.Cols = segCols.Selected <= 0 ? "auto" : segCols.Items[segCols.Selected];
                PlaceAll();
                SaveState();
            };

            // ---- ลากขอบแถบเพื่อปรับความกว้าง ----
            sideSplit.MouseEnter += delegate { if (!sideDrag) sideSplit.BackColor = UI.Ln; };
            sideSplit.MouseLeave += delegate { if (!sideDrag) sideSplit.BackColor = UI.Bg; };
            sideSplit.MouseDown += delegate (object s, MouseEventArgs e)
            {
                if (e.Button != MouseButtons.Left) return;
                sideDrag = true; sideDragX = Cursor.Position.X; sideDragW = St.SideW;
            };
            sideSplit.MouseMove += delegate
            {
                if (!sideDrag) return;
                int nw = (int)Math.Round((UI.S(sideDragW) + (Cursor.Position.X - sideDragX)) / UI.Scale);
                St.SideW = Math.Max(200, Math.Min(460, nw));
                LayoutAll();
            };
            sideSplit.MouseUp += delegate { if (!sideDrag) return; sideDrag = false; sideSplit.BackColor = UI.Bg; SaveState(); };
            sideSplit.DoubleClick += delegate { St.SideW = 264; SaveState(); LayoutAll(); };

            toast = new ToastPanel();
            stage.Controls.Add(toast);
        }

        void BuildViews(bool start)
        {
            foreach (Pane p in St.Panes)
            {
                PaneView v = AddView(p);
                if (start && !p.IsLab) v.Start();
            }
        }

        PaneView AddView(Pane p)
        {
            PaneView v = new PaneView(this, p);
            Views.Add(v);
            stage.Controls.Add(v);
            return v;
        }

        // ---------- จัดวาง ----------
        void LayoutAll()
        {
            if (!uiReady) return;
            int h = ClientSize.Height, w = ClientSize.Width;
            if (w < 50 || h < 50) return;
            int rw = UI.S(68);
            rail.SetBounds(0, 0, rw, h);
            bool showSide = !St.SideHidden;
            int sw = showSide ? UI.S(St.SideW) : 0;
            side.Visible = showSide;
            sideSplit.Visible = showSide;
            side.SetBounds(rw, 0, sw, h);
            int ssw = showSide ? UI.S(5) : 0;
            sideSplit.SetBounds(rw + sw, 0, ssw, h);
            stage.SetBounds(rw + sw + ssw, 0, Math.Max(10, w - rw - sw - ssw), h);

            logo.SetBounds((rw - UI.S(40)) / 2, UI.S(10), UI.S(40), UI.S(40));
            brand.SetBounds(0, UI.S(52), rw, UI.S(16));
            int ih = UI.S(52), iw = rw;
            int y = UI.S(86);
            riGrid.SetBounds(0, y, iw, ih); y += ih + UI.S(2);
            riSingle.SetBounds(0, y, iw, ih); y += ih + UI.S(2);
            riLab.SetBounds(0, y, iw, ih);
            int by = h - UI.S(8) - ih;
            riMenu.SetBounds(0, by, iw, ih); by -= ih + UI.S(2);
            riMute.SetBounds(0, by, iw, ih); by -= ih + UI.S(2);
            riSide.SetBounds(0, by, iw, ih);

            if (showSide) LayoutSide(sw, h);
            PlaceAll();
            PositionToast();
        }

        void LayoutSide(int sw, int h)
        {
            int pad = UI.S(10), gap = UI.S(8);
            int inner = sw - 2 * pad;
            lblTitle.SetBounds(pad + UI.S(2), UI.S(12), Math.Max(10, sw - UI.S(130)), UI.S(24));
            lblOnline.SetBounds(sw - pad - UI.S(110), UI.S(14), UI.S(110), UI.S(20));

            int y = h - pad;
            int statH = UI.S(66); y -= statH; statBar.SetBounds(pad, y, inner, statH);
            y -= gap; int resetH = UI.S(30); y -= resetH; bReset.SetBounds(pad, y, inner, resetH);
            y -= gap; int segH = UI.S(30); y -= segH;
            lblCols.SetBounds(pad + UI.S(2), y, UI.S(56), segH);
            segCols.SetBounds(pad + UI.S(60), y, inner - UI.S(60), segH);
            y -= gap; int tileH = UI.S(78); y -= tileH;
            int half = (inner - gap) / 2;
            tileGrid.SetBounds(pad, y, half, tileH);
            tileFlex.SetBounds(pad + half + gap, y, inner - half - gap, tileH);
            y -= gap; int addH = UI.S(36); y -= addH;
            int rw2 = UI.S(122);
            bAdd.SetBounds(pad, y, inner - rw2 - UI.S(6), addH);
            bReloadAll.SetBounds(sw - pad - rw2, y, rw2, addH);
            int listTop = UI.S(46);
            listPanel.SetBounds(pad, listTop, inner, Math.Max(20, y - gap - listTop));
            LayoutList();
        }

        void LayoutList()
        {
            int wRow = Math.Max(50, listPanel.ClientSize.Width);
            int y = 0, rh = UI.S(62), gap = UI.S(6);
            foreach (ItemRow r in Rows)
            {
                r.Pnl.SetBounds(0, y, wRow, rh);
                y += rh + gap;
            }
        }

        SizeSet GetSizes(Plan L)
        {
            SizeSet s;
            if (!St.Sizes.TryGetValue(L.Key, out s) || !LayoutMath.SizesFit(s, L))
            {
                s = LayoutMath.DefaultSizes(L);
                St.Sizes[L.Key] = s;
            }
            return s;
        }

        void PlaceAll()
        {
            if (!uiReady || stage.Width < 60 || stage.Height < 60) return;
            int g = UI.S(6), m = UI.S(6);
            Rectangle area = new Rectangle(m, m, stage.Width - 2 * m, stage.Height - 2 * m);
            curMains = Views.Where(v => !v.P.IsLab).ToList();
            Plan L = LayoutMath.Make(curMains.Count, St.Layout, St.Cols);
            curPlan = L;
            SizeSet sz = GetSizes(L);
            int[] cx, cw, ry, rh;
            LayoutMath.Tracks(area.X, area.Width, sz.C, g, out cx, out cw);
            LayoutMath.Tracks(area.Y, area.Height, sz.R, g, out ry, out rh);

            stage.SuspendLayout();
            for (int i = 0; i < curMains.Count; i++)
            {
                PaneView v = curMains[i];
                Rectangle b = LayoutMath.CellRect(L.Cells[i], cx, cw, ry, rh);
                if (v.Bounds != b) v.Bounds = b;
                v.Visible = true;
            }

            string sig = L.Key + "|" + string.Join(",", curMains.Select(v => v.P.Id).ToArray());
            if (sig != splitSig)
            {
                splitSig = sig;
                foreach (Split s in Splits) { stage.Controls.Remove(s); s.Dispose(); }
                Splits.Clear();
                foreach (int[] d in L.V) Splits.Add(NewSplit('c', d[0], d[1], d[2]));
                foreach (int[] d in L.H) Splits.Add(NewSplit('r', d[0], d[1], d[2]));
            }
            foreach (Split s in Splits)
            {
                if (s.Axis == 'c')
                    s.Bounds = new Rectangle(cx[s.K] + cw[s.K], ry[s.A0], g, ry[s.A1] + rh[s.A1] - ry[s.A0]);
                else
                    s.Bounds = new Rectangle(cx[s.A0], ry[s.K] + rh[s.K], cx[s.A1] + cw[s.A1] - cx[s.A0], g);
            }

            // โหมดเดี่ยว / ห้องแล็บ: จอที่เลือกขยายเต็มพื้นที่ (จออื่นยังทำงานอยู่ด้านหลัง)
            Rectangle full = new Rectangle(m, m, area.Width, area.Height);
            PaneView lab = Views.FirstOrDefault(v => v.P.IsLab);
            bool gridMode = St.Mode == "grid";
            foreach (Split s in Splits) s.Visible = gridMode;
            if (St.Mode == "single")
            {
                PaneView a = SinglePane();
                if (a != null) { a.Bounds = full; a.BringToFront(); }
            }
            if (lab != null)
            {
                if (St.Mode == "lab") { lab.Bounds = full; lab.Visible = true; lab.BringToFront(); }
                else lab.Visible = false;
            }
            if (gridMode) foreach (Split s in Splits) s.BringToFront();
            if (toast.Visible) toast.BringToFront();
            stage.ResumeLayout(true);
        }

        Split NewSplit(char axis, int k, int a0, int a1)
        {
            Split s = new Split();
            s.Axis = axis; s.K = k; s.A0 = a0; s.A1 = a1;
            s.BackColor = UI.Bg;
            s.Cursor = axis == 'c' ? Cursors.VSplit : Cursors.HSplit;
            s.MouseEnter += delegate { if (dragSplit == null) s.BackColor = UI.Accent; };
            s.MouseLeave += delegate { if (dragSplit != s) s.BackColor = UI.Bg; };
            s.MouseDown += SplitDown;
            s.MouseMove += SplitMove;
            s.MouseUp += SplitUp;
            s.DoubleClick += delegate { ResetSizes(); };
            stage.Controls.Add(s);
            return s;
        }

        void SplitDown(object sender, MouseEventArgs e)
        {
            if (e.Button != MouseButtons.Left || curPlan == null) return;
            Split s = (Split)sender;
            SizeSet sz = GetSizes(curPlan);
            double[] arr = s.Axis == 'c' ? sz.C : sz.R;
            if (s.K + 1 >= arr.Length) return;
            dragSplit = s;
            s.BackColor = UI.Accent;
            dragStart = Cursor.Position;
            dragA = arr[s.K];
            dragB = arr[s.K + 1];
            int g = UI.S(6), m = UI.S(6);
            int total = (s.Axis == 'c' ? stage.Width : stage.Height) - 2 * m - g * (arr.Length - 1);
            double sum = 0;
            foreach (double f in arr) sum += f;
            dragPpf = Math.Max(1.0, total / sum);
        }

        void SplitMove(object sender, MouseEventArgs e)
        {
            if (dragSplit == null) return;
            if ((Control.MouseButtons & MouseButtons.Left) == 0) { SplitUp(sender, e); return; }
            int now = Environment.TickCount;
            if (now - lastPlaceTick < 12) return;   // จำกัดความถี่การจัดวางให้ลื่น
            lastPlaceTick = now;
            Point p = Cursor.Position;
            double dpx = dragSplit.Axis == 'c' ? p.X - dragStart.X : p.Y - dragStart.Y;
            double d = dpx / dragPpf;
            double min = 0.2;
            double na = Math.Max(min, Math.Min(dragA + dragB - min, dragA + d));
            SizeSet sz = GetSizes(curPlan);
            double[] arr = dragSplit.Axis == 'c' ? sz.C : sz.R;
            arr[dragSplit.K] = na;
            arr[dragSplit.K + 1] = dragA + dragB - na;
            PlaceAll();
        }

        void SplitUp(object sender, MouseEventArgs e)
        {
            if (dragSplit == null) return;
            dragSplit.BackColor = UI.Bg;
            dragSplit = null;
            PlaceAll();
            SaveState();
        }

        void ResetSizes()
        {
            if (curPlan == null) return;
            St.Sizes.Remove(curPlan.Key);
            PlaceAll();
            SaveState();
        }

        // ---------- รายการจอด้านซ้าย ----------
        void RebuildList()
        {
            listPanel.SuspendLayout();
            foreach (ItemRow r in Rows) { listPanel.Controls.Remove(r.Pnl); r.Pnl.Dispose(); }
            Rows.Clear();
            foreach (PaneView v in Views) Rows.Add(MakeRow(v));
            listPanel.ResumeLayout(true);
            LayoutList();
            UpdateList();
        }

        ItemRow MakeRow(PaneView v)
        {
            ItemRow r = new ItemRow();
            r.View = v;
            r.Pnl = new RowPanel();
            r.Pnl.Tip = Tip;
            r.Pnl.BackColor = UI.Pnl;
            listPanel.Controls.Add(r.Pnl);
            r.Pnl.RowDown += delegate { SetActive(v.P.Id); DragBegin(v); };
            r.Pnl.RowMove += delegate { DragMove(); };
            r.Pnl.RowUp += delegate { DragEnd(); };
            r.Pnl.IconClick += delegate (int i)
            {
                if (i == 0) EditPane(v, false);
                else if (i == 1) TogglePower(v);
                else DeletePane(v);
            };
            return r;
        }

        void UpdateList()
        {
            if (!uiReady) return;
            int n = 0, online = 0, total = 0;
            foreach (ItemRow r in Rows)
            {
                PaneView v = r.View;
                Pane p = v.P;
                RowPanel rp = r.Pnl;
                rp.Number = p.IsLab ? 0 : ++n;
                rp.IsLab = p.IsLab;
                rp.Title = p.Name;
                rp.Note = p.Note;
                rp.Tint = UI.ParseColor(p.Color, UI.Blue);
                string st = v.StatusText();
                if (v.Restarts > 0) st += " (รีสตาร์ต " + v.Restarts + ")";
                rp.Status = st;
                rp.StatusColor = v.StatusColor();
                rp.Stats = (v.Wv != null && v.RamMb > 0) ? string.Format("{0:N0} MB · {1:0.0}%", v.RamMb, v.Cpu) : "";
                rp.Active = St.Active == p.Id;
                rp.Invalidate();
                if (!p.IsLab) { total++; if (p.On && v.Wv != null) online++; }
            }
            lblOnline.Text = online + "/" + total + " ออนไลน์";
        }

        void RefreshHeaders()
        {
            int n = 0;
            foreach (PaneView v in Views)
            {
                v.Index = v.P.IsLab ? 0 : n++;
                v.RefreshHeader();
            }
        }

        public void OnPaneChanged()
        {
            if (!uiReady) return;
            UpdateList();
        }

        void UpdateActive()
        {
            foreach (PaneView v in Views) v.SetActiveVisual(v.P.Id == St.Active);
        }

        void UpdateRail()
        {
            riGrid.Selected = St.Mode == "grid";
            riSingle.Selected = St.Mode == "single";
            riLab.Selected = St.Mode == "lab";
            riSide.Selected = !St.SideHidden;
            bool allMuted = Views.Count > 0 && Views.All(v => v.P.Muted);
            riMute.Icon = allMuted ? Ic.SpeakerOff : Ic.Speaker;
            tileGrid.Selected = St.Layout == "grid";
            tileFlex.Selected = St.Layout == "flex";
            updatingUi = true;
            int idx = 0;
            if (St.Cols != "auto") { int c; if (int.TryParse(St.Cols, out c) && c >= 1 && c <= 5) idx = c; }
            segCols.Selected = idx;
            updatingUi = false;
            segCols.Enabled = St.Layout == "grid" && St.Mode == "grid";
            bReset.Enabled = St.Mode == "grid";
            rail.Invalidate(true);
            side.Invalidate(true);
        }

        // ---------- โหมดและจอที่เลือก ----------
        public void SetMode(string m)
        {
            if (St.Mode == "lab" && m != "lab")
            {
                PaneView back = ViewOf(St.LastMain);
                if (back != null && !back.P.IsLab) St.Active = back.P.Id;
                else
                {
                    PaneView f = Views.FirstOrDefault(x => !x.P.IsLab);
                    St.Active = f != null ? f.P.Id : "";
                }
            }
            St.Mode = m;
            PlaceAll();
            UpdateRail();
            UpdateActive();
            UpdateList();
            SaveState();
            if (m != "lab") FocusWeb(ViewOf(St.Active));
        }

        void SetLayout(string layout)
        {
            St.Layout = layout;
            if (St.Mode != "grid") { SetMode("grid"); return; }
            PlaceAll();
            UpdateRail();
            SaveState();
        }

        public void SetActive(string id)
        {
            if (St.Active == id) return;
            PaneView v = ViewOf(id);
            if (v == null) return;
            if (v.P.IsLab) { ShowLab(); return; }
            St.LastMain = id;
            if (St.Mode == "lab")
            {
                St.Active = id;
                SetMode(St.PrevMode == "single" ? "single" : "grid");
                return;
            }
            St.Active = id;
            if (St.Mode == "single") PlaceAll();
            UpdateActive();
            UpdateList();
            SaveState();
            FocusWeb(v);
        }

        // จอในโหมดเดี่ยวที่กำลังแสดง
        PaneView SinglePane()
        {
            PaneView a = ViewOf(St.Active);
            if (a == null || a.P.IsLab) a = ViewOf(St.LastMain);
            if (a == null || a.P.IsLab) a = Views.FirstOrDefault(v => !v.P.IsLab);
            return a;
        }

        // จอนี้แสดงอยู่บนจอจริงๆ ในโหมดตอนนี้ไหม (จอที่ถูกบังด้านหลังห้องแล็บ/โหมดเดี่ยว ไม่นับ)
        bool IsShown(PaneView v)
        {
            if (!v.Visible) return false;
            if (St.Mode == "lab") return v.P.IsLab;
            if (v.P.IsLab) return false;
            if (St.Mode == "single") return v == SinglePane();
            return true;
        }

        // เหตุการณ์โฟกัสจากหน้าเว็บ: นับเฉพาะจอที่แสดงอยู่จริง ไม่งั้นจอที่ถูกบังจะดึงโหมดกลับ (ทำให้ห้องแล็บกระพริบ)
        public void FocusEvent(PaneView v)
        {
            if (IsShown(v)) SetActive(v.P.Id);
        }

        // ย้ายโฟกัสคีย์บอร์ดเข้าหน้าเว็บของจอนั้น (ถ้ายังไม่อยู่ที่นั่น)
        void FocusWeb(PaneView v)
        {
            try
            {
                if (v == null || v.Wv == null || !v.Visible) return;
                if (v.OwnsFocus(Native.GetFocus())) return;
                v.Wv.Focus();
            }
            catch (Exception) { }
        }

        public void OnPaneReady(PaneView v)
        {
            if (St.Active == v.P.Id && IsShown(v)) FocusWeb(v);
        }

        void FocusPane(PaneView v)
        {
            SetActive(v.P.Id);
            try { if (v.Wv != null) v.Wv.Focus(); } catch (Exception) { }
        }

        void FocusTick(object sender, EventArgs e)
        {
            if (dragging) return;
            try
            {
                IntPtr f = Native.GetFocus();
                if (f == IntPtr.Zero) return;
                foreach (PaneView v in Views)
                {
                    if (!IsShown(v)) continue;
                    if (v.OwnsFocus(f))
                    {
                        if (St.Active != v.P.Id) SetActive(v.P.Id);
                        return;
                    }
                }
            }
            catch (Exception) { }
        }

        // ---------- คีย์ลัด ----------
        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            string a = KeyMap.Resolve(keyData);
            if (a != null) { RunAction(a); return true; }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        public void RunAction(string a)
        {
            PaneView act = ViewOf(St.Active);
            if (a.StartsWith("focus:"))
            {
                int n;
                if (int.TryParse(a.Substring(6), out n))
                {
                    List<PaneView> mains = Views.Where(v => !v.P.IsLab).ToList();
                    if (n >= 1 && n <= mains.Count) FocusPane(mains[n - 1]);
                }
                return;
            }
            switch (a)
            {
                case "reload": if (act != null) act.Reload(); break;
                case "reload-all":
                    foreach (PaneView v in Views) if (v.Wv != null) v.Reload();
                    Toast("รีเฟรชทุกจอแล้ว", false);
                    break;
                case "next": Cycle(1); break;
                case "prev": Cycle(-1); break;
                case "mute-all":
                    {
                        bool to = !Views.All(v => v.P.Muted);
                        foreach (PaneView v in Views) v.SetMuted(to);
                        UpdateRail();
                        SaveState();
                        Toast(to ? "ปิดเสียงทุกจอ" : "เปิดเสียงทุกจอ", false);
                    }
                    break;
                case "toggle-view": SetMode(St.Mode == "single" ? "grid" : "single"); break;
                case "add": AddPane(); break;
                case "toggle-side": St.SideHidden = !St.SideHidden; SaveState(); LayoutAll(); UpdateRail(); break;
                case "zoom-in": if (act != null) act.Zoom(10); break;
                case "zoom-out": if (act != null) act.Zoom(-10); break;
                case "zoom-reset": if (act != null) act.Zoom(100 - act.P.Zoom); break;
                case "fullscreen": ToggleFull(); break;
                case "lab":
                    if (St.Mode == "lab") SetMode(St.PrevMode == "single" ? "single" : "grid");
                    else ShowLab();
                    break;
            }
        }

        void Cycle(int dir)
        {
            List<PaneView> mains = Views.Where(v => !v.P.IsLab).ToList();
            if (mains.Count == 0) return;
            int i = mains.FindIndex(v => v.P.Id == St.Active);
            int j = i < 0 ? (dir > 0 ? 0 : mains.Count - 1) : (i + dir + mains.Count) % mains.Count;
            FocusPane(mains[j]);
        }

        void ToggleFull()
        {
            if (!fullScreen)
            {
                prevState = WindowState; prevStyle = FormBorderStyle;
                FormBorderStyle = FormBorderStyle.None;
                WindowState = FormWindowState.Normal;
                WindowState = FormWindowState.Maximized;
                fullScreen = true;
            }
            else
            {
                FormBorderStyle = prevStyle;
                WindowState = prevState;
                fullScreen = false;
            }
        }

        void ShowKeys()
        {
            MessageBox.Show(this,
                "Ctrl+1…9        ไปจอที่ 1–9" + Environment.NewLine +
                "Ctrl+Tab / Ctrl+Shift+Tab   จอถัดไป / ก่อนหน้า" + Environment.NewLine +
                "F5 หรือ Ctrl+R   รีเฟรชจอที่เลือก" + Environment.NewLine +
                "Ctrl+Shift+R     รีเฟรชทุกจอ" + Environment.NewLine +
                "Ctrl+M           ปิด/เปิดเสียงทุกจอ" + Environment.NewLine +
                "Ctrl+D           สลับโหมดตาราง/เดี่ยว" + Environment.NewLine +
                "Ctrl+L           เข้า/ออกห้องแล็บ" + Environment.NewLine +
                "Ctrl+N           เพิ่มจอ" + Environment.NewLine +
                "Ctrl+B           ซ่อน/แสดงแถบซ้าย" + Environment.NewLine +
                "Ctrl + / Ctrl - / Ctrl 0   ซูมเข้า/ออก/รีเซ็ต (จอที่เลือก)" + Environment.NewLine +
                "F11              เต็มจอ",
                "คีย์ลัด", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        // ---------- ลากสลับจอด้วยเมาส์ ----------
        public void DragBegin(PaneView v)
        {
            if (St.Mode != "grid" || v.P.IsLab) { dragSrc = null; return; }
            dragSrc = v;
            dragging = false;
            dragOrigin = Cursor.Position;
        }

        public void DragMove()
        {
            if (dragSrc == null) return;
            if ((Control.MouseButtons & MouseButtons.Left) == 0) { DragEnd(); return; }
            Point p = Cursor.Position;
            if (!dragging)
            {
                if (Math.Abs(p.X - dragOrigin.X) + Math.Abs(p.Y - dragOrigin.Y) < UI.S(10)) return;
                dragging = true;
                ghost.Caption = "↔ " + dragSrc.P.Name;
                using (Graphics g = ghost.CreateGraphics())
                    ghost.Width = Math.Min(UI.S(320), UI.TextW(g, ghost.Caption, ghost.Font) + UI.S(32));
                ghost.Height = UI.S(34);
                ghost.Visible = true;
                ghost.BringToFront();
                Cursor = Cursors.SizeAll;
            }
            Point c = PointToClient(p);
            ghost.Location = new Point(c.X + UI.S(16), c.Y + UI.S(12));
            PaneView t = HitPane(p);
            if (t == dragSrc) t = null;
            SetDragHot(t);
        }

        PaneView HitPane(Point screen)
        {
            foreach (PaneView v in curMains)
                if (v.Visible && v.RectangleToScreen(v.ClientRectangle).Contains(screen)) return v;
            if (listPanel.RectangleToScreen(listPanel.ClientRectangle).Contains(screen))
            {
                foreach (ItemRow r in Rows)
                    if (!r.View.P.IsLab && r.Pnl.RectangleToScreen(r.Pnl.ClientRectangle).Contains(screen)) return r.View;
            }
            return null;
        }

        void SetDragHot(PaneView t)
        {
            if (dragHot == t) return;
            if (dragHot != null)
            {
                dragHot.SetDrop(false);
                ItemRow o = Rows.FirstOrDefault(r => r.View == dragHot);
                if (o != null) { o.Pnl.DropHot = false; o.Pnl.Invalidate(); }
            }
            dragHot = t;
            if (t != null)
            {
                t.SetDrop(true);
                ItemRow n = Rows.FirstOrDefault(r => r.View == t);
                if (n != null) { n.Pnl.DropHot = true; n.Pnl.Invalidate(); }
            }
        }

        public void DragEnd()
        {
            PaneView src = dragSrc, hot = dragHot;
            bool did = dragging;
            dragSrc = null;
            dragging = false;
            SetDragHot(null);
            ghost.Visible = false;
            Cursor = Cursors.Default;
            if (did && src != null && hot != null && hot != src) SwapPanes(src, hot);
        }

        void SwapPanes(PaneView a, PaneView b)
        {
            int i = Views.IndexOf(a), j = Views.IndexOf(b);
            if (i < 0 || j < 0 || i == j || a.P.IsLab || b.P.IsLab) return;
            Views[i] = b; Views[j] = a;
            Pane tp = St.Panes[i]; St.Panes[i] = St.Panes[j]; St.Panes[j] = tp;
            RefreshHeaders();
            RebuildList();
            PlaceAll();
            SaveState();
            Toast("สลับ \"" + a.P.Name + "\" กับ \"" + b.P.Name + "\"", false);
        }

        // ---------- เพิ่ม / แก้ไข / ลบ ----------
        void AddPane()
        {
            Pane p = new Pane();
            p.Id = Ids.New();
            p.Name = "จอ " + (St.Panes.Count(x => !x.IsLab) + 1);
            St.Panes.Add(p);
            PaneView v = AddView(p);
            v.Start();
            if (St.Mode == "lab") St.Mode = "grid";
            St.Active = p.Id;
            St.LastMain = p.Id;
            RefreshHeaders();
            RebuildList();
            PlaceAll();
            UpdateRail();
            UpdateActive();
            SaveState();
            EditPane(v, true);
        }

        static string NormalizeUrl(string s)
        {
            s = (s ?? "").Trim();
            if (s.Length == 0) return "https://www.google.com";
            if (s.StartsWith("http://", StringComparison.OrdinalIgnoreCase) || s.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) return s;
            if (s.IndexOf(' ') < 0 && (s.IndexOf('.') > 0 || s.StartsWith("localhost", StringComparison.OrdinalIgnoreCase))) return "https://" + s;
            return "https://www.google.com/search?q=" + Uri.EscapeDataString(s);
        }

        public void EditPane(PaneView v, bool isNew)
        {
            EditDialog dlg = new EditDialog(v.P, isNew, true);
            DialogResult r = dlg.ShowDialog(this);
            string act = dlg.Action;
            string name = dlg.NameValue, url = dlg.UrlValue, note = dlg.NoteValue, color = dlg.ColorValue;
            int reload = dlg.ReloadValue;
            dlg.Dispose();
            if (r != DialogResult.OK) return;
            if (act == "delete") { DeletePane(v); return; }

            string nu = NormalizeUrl(url);
            bool urlChanged = nu != v.P.Url;
            if (name.Length > 0) v.P.Name = name;
            v.P.Url = nu;
            v.P.Note = note;
            v.P.Color = color;
            v.P.ReloadMin = reload;
            v.LastLoad = DateTime.Now;
            if (v.Wv == null) { v.P.On = true; v.Start(); }
            else if (urlChanged) v.Navigate(nu);
            RefreshHeaders();
            UpdateList();
            SaveState();
            if (act == "clear") ClearData(v);
        }

        public void TogglePower(PaneView v)
        {
            v.P.On = !v.P.On;
            if (v.P.On) v.Start(); else v.Stop();
            SaveState();
            UpdateList();
        }

        public void MovePane(PaneView v, int dir)
        {
            int i = Views.IndexOf(v);
            if (i < 0) return;
            int j = i + dir;
            while (j >= 0 && j < Views.Count && Views[j].P.IsLab) j += dir;
            if (j < 0 || j >= Views.Count) return;
            SwapPanes(Views[i], Views[j]);
        }

        public void DeletePane(PaneView v)
        {
            if (MessageBox.Show(this, "ลบจอ \"" + v.P.Name + "\" ใช่ไหม?", "ลบจอ", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
            string folder = Path.Combine(Paths.Profiles, v.P.Id);
            string id = v.P.Id;
            Views.Remove(v);
            St.Panes.Remove(v.P);
            stage.Controls.Remove(v);
            v.Dispose();
            if (St.Active == id)
            {
                PaneView f = Views.FirstOrDefault(x => !x.P.IsLab);
                St.Active = f != null ? f.P.Id : "";
            }
            if (St.LastMain == id) St.LastMain = St.Active;
            if (St.Mode == "lab" && !Views.Any(x => x.P.IsLab)) St.Mode = "grid";
            System.Threading.ThreadPool.QueueUserWorkItem(delegate
            {
                System.Threading.Thread.Sleep(4000);
                try { Directory.Delete(folder, true); } catch (Exception) { }
            });
            splitSig = "";
            RefreshHeaders();
            RebuildList();
            PlaceAll();
            UpdateRail();
            UpdateActive();
            SaveState();
        }

        public async void ClearData(PaneView v)
        {
            if (MessageBox.Show(this, "ล้างคุกกี้ แคช และการล็อกอินของจอ \"" + v.P.Name + "\" ใช่ไหม?" + Environment.NewLine + "เว็บ/เกมในจอนี้จะออกจากระบบ ต้องล็อกอินใหม่", "ล้างข้อมูลเว็บ", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
            bool done = false;
            try
            {
                if (v.Wv != null && v.Wv.CoreWebView2 != null)
                {
                    await v.Wv.CoreWebView2.Profile.ClearBrowsingDataAsync();
                    done = true;
                }
            }
            catch (Exception ex) { UI.Log("clear data: " + ex); }
            if (done)
            {
                bool wasOn = v.P.On;
                v.Stop();
                await Task.Delay(400);
                v.P.On = wasOn;
                if (wasOn) v.Start();
            }
            else
            {
                bool wasOn = v.P.On;
                v.Stop();
                await Task.Delay(2000);
                try { Directory.Delete(Path.Combine(Paths.Profiles, v.P.Id), true); done = true; }
                catch (Exception ex) { UI.Log("delete profile: " + ex); }
                v.P.On = wasOn;
                if (wasOn) v.Start();
            }
            Toast(done ? "ล้างข้อมูลจอ \"" + v.P.Name + "\" แล้ว ลองล็อกอินใหม่ได้เลย" : "ล้างข้อมูลไม่สำเร็จ ลองปิดจอแล้วทำใหม่", !done);
        }

        // ---------- ห้องแล็บ / ส่งบิลด์ ----------
        PaneView EnsureLab()
        {
            PaneView lab = Views.FirstOrDefault(v => v.P.IsLab);
            if (lab != null) return lab;
            Pane p = new Pane();
            p.Id = Ids.New();
            p.Name = "ห้องแล็บ";
            p.Url = St.LabUrl;
            p.IsLab = true;
            St.Panes.Add(p);
            lab = AddView(p);
            RefreshHeaders();
            RebuildList();
            return lab;
        }

        void ShowLab()
        {
            PaneView lab = EnsureLab();
            if (lab.Wv == null) { lab.P.On = true; lab.Start(); }
            EnterLabMode(lab);
        }

        void EnterLabMode(PaneView lab)
        {
            if (St.Mode != "lab")
            {
                St.PrevMode = St.Mode;
                PaneView cur = ViewOf(St.Active);
                if (cur != null && !cur.P.IsLab) St.LastMain = cur.P.Id;
            }
            St.Mode = "lab";
            St.Active = lab.P.Id;
            PlaceAll();
            UpdateRail();
            UpdateActive();
            UpdateList();
            SaveState();
            FocusWeb(lab);
        }

        static string JsString(string s)
        {
            return "\"" + (s ?? "").Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        }

        public async void SendBuild(PaneView v)
        {
            try
            {
                string raw = await v.Eval(Grab.Js.Replace("__LAB__", JsString(St.LabUrl)));
                if (string.IsNullOrEmpty(raw) || raw == "null") { Toast("จอนี้ยังไม่พร้อม รอให้เกมโหลดเสร็จก่อน", true); return; }
                JavaScriptSerializer js = new JavaScriptSerializer();
                Dictionary<string, object> d = js.DeserializeObject(raw) as Dictionary<string, object>;
                object okObj;
                bool ok = d != null && d.TryGetValue("ok", out okObj) && okObj is bool && (bool)okObj;
                if (!ok)
                {
                    object msg;
                    string m = (d != null && d.TryGetValue("msg", out msg)) ? Convert.ToString(msg) : "ดึงบิลด์ไม่สำเร็จ";
                    Toast(m, true);
                    return;
                }
                string url = Convert.ToString(d["url"]);
                object nm;
                string who = d.TryGetValue("name", out nm) ? Convert.ToString(nm) : "ตัวละคร";
                PaneView lab = EnsureLab();
                lab.P.On = true;
                lab.NavigateFresh(url);
                EnterLabMode(lab);
                Toast("ส่งบิลด์ของ " + who + " ไปห้องแล็บแล้ว", false);
            }
            catch (Exception ex)
            {
                UI.Log("send build: " + ex);
                Toast("ส่งบิลด์ไม่สำเร็จ: " + ex.Message, true);
            }
        }

        void SetLabUrl()
        {
            string r = Prompt.Ask(this, "ลิงก์ห้องแล็บ", "ลิงก์ห้องแล็บที่จะเปิดเมื่อกดส่งบิลด์", St.LabUrl);
            if (r == null) return;
            if (!r.StartsWith("http://", StringComparison.OrdinalIgnoreCase) && !r.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) r = AppState.DefaultLab;
            St.LabUrl = r;
            SaveState();
            Toast("ตั้งลิงก์ห้องแล็บแล้ว", false);
        }

        // ---------- สถิติ RAM / CPU ----------
        async void StatsTick(object sender, EventArgs e)
        {
            statTicks++;
            if (statBusy) { statSkip = "รอบก่อนหน้ายังไม่เสร็จ"; return; }
            if (!uiReady || WindowState == FormWindowState.Minimized || !Visible) { statSkip = "หน้าต่างถูกย่อ/ซ่อน"; return; }
            statSkip = "";
            statBusy = true;
            try
            {
                List<KeyValuePair<string, uint>> roots = new List<KeyValuePair<string, uint>>();
                foreach (PaneView v in Views)
                {
                    uint pid = v.BrowserPid();
                    if (pid != 0) roots.Add(new KeyValuePair<string, uint>(v.P.Id, pid));
                }
                uint self = (uint)Process.GetCurrentProcess().Id;
                StatResult r = await Task.Run(() => sampler.Sample(roots, self, Native.ParentMap()));
                lastStat = r;
                statApplied++;
                statLastError = null;
                ApplyStats(r);
            }
            catch (Exception ex)
            {
                statLastError = ex.GetType().Name + ": " + ex.Message;
                if (!statErrLogged)
                {
                    statErrLogged = true;
                    UI.Log("stats: " + ex);
                    Toast("อ่านสถิติ RAM/CPU ไม่ได้ ดู เมนู > ตรวจสถิติ RAM/CPU", true);
                }
            }
            finally { statBusy = false; }
        }

        void ShowStatsDiag()
        {
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("Nightcamp Viewer v" + Version + "  |  process id " + Process.GetCurrentProcess().Id + "  |  64-bit: " + Environment.Is64BitProcess);
            sb.AppendLine("ตัวจับเวลาทำงาน " + statTicks + " รอบ  |  วัดสำเร็จ " + statApplied + " รอบ" + (statSkip != "" ? "  |  ข้ามล่าสุดเพราะ: " + statSkip : ""));
            if (statLastError != null) sb.AppendLine("ข้อผิดพลาดล่าสุด: " + statLastError);
            if (lastStat != null)
            {
                sb.AppendLine("process ในเครื่อง " + lastStat.ParentMapSize + " ตัว  |  อยู่ใต้โปรแกรม " + lastStat.SelfTreeCount + " ตัว  |  อ่านได้ " + lastStat.ReadOk + "  อ่านไม่ได้ " + lastStat.ReadFail);
                if (!string.IsNullOrEmpty(lastStat.FirstError)) sb.AppendLine("ตัวอย่างข้อผิดพลาด: " + lastStat.FirstError);
                sb.AppendLine(string.Format("รวม RAM {0:N0} MB  |  CPU {1:0.0}%", lastStat.TotalRam, lastStat.TotalCpu));
            }
            else sb.AppendLine("ยังไม่มีผลการวัดเลย");
            PaneView labView = Views.FirstOrDefault(x => x.P.IsLab);
            if (labView == null) sb.AppendLine("ห้องแล็บ: ยังไม่ได้สร้างจอ (กดปุ่ม แล็บ เพื่อสร้าง)");
            else sb.AppendLine("ห้องแล็บ: เปิดอยู่=" + (labView.Wv != null) + "  มองเห็น=" + labView.Visible + "  โหมดตอนนี้=" + St.Mode + "  สถานะ=" + labView.StatusText() + (labView.Error != null ? "  ข้อผิดพลาด=" + labView.Error : "") + "  ลิงก์=" + St.LabUrl);
            foreach (PaneView v in Views)
            {
                uint pid = v.BrowserPid();
                sb.AppendLine("• " + v.P.Name + ": browser pid " + pid + (v.Wv == null ? " (จอปิดอยู่)" : "") + string.Format("  RAM {0:N0} MB  CPU {1:0.0}%", v.RamMb, v.Cpu));
            }
            string text = sb.ToString();
            bool copied = false;
            try { Clipboard.SetText(text); copied = true; } catch (Exception) { }
            MessageBox.Show(this, text + Environment.NewLine + (copied ? "(คัดลอกข้อความนี้ไว้ในคลิปบอร์ดแล้ว วางส่งให้ผู้ช่วยได้เลย)" : ""), "ตรวจสถิติ RAM/CPU", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        void ApplyStats(StatResult r)
        {
            foreach (PaneView v in Views)
            {
                double[] s;
                if (r.Pane.TryGetValue(v.P.Id, out s)) v.SetStats(s[0], s[1]);
                else v.SetStats(0, 0);
            }
            statBar.HasData = true;
            statBar.RamMb = r.TotalRam;
            statBar.Cpu = r.TotalCpu;
            statBar.Invalidate();
            UpdateList();
        }

        // ---------- นำเข้า / สำรอง / อื่นๆ ----------
        void ImportOld()
        {
            OpenFileDialog dlg = new OpenFileDialog();
            dlg.Title = "เลือกไฟล์สำรองค่าของ Nightcamp Viewer รุ่นเดิม";
            dlg.Filter = "ไฟล์สำรองค่า (*.json)|*.json|ทุกไฟล์|*.*";
            if (dlg.ShowDialog(this) != DialogResult.OK) return;
            try
            {
                AppState ns = Importer.FromOld(File.ReadAllText(dlg.FileName, Encoding.UTF8));
                if (MessageBox.Show(this, "นำเข้า " + ns.Panes.Count + " จอ แทนที่ค่าปัจจุบันทั้งหมดใช่ไหม?" + Environment.NewLine + "(ล็อกอินเว็บจะไม่ถูกนำมา ต้องล็อกอินใหม่ในแต่ละจอ)", "นำเข้าค่า", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
                ReplaceState(ns);
                Toast("นำเข้าค่าแล้ว " + ns.Panes.Count + " จอ", false);
            }
            catch (Exception ex) { MessageBox.Show(this, "นำเข้าไม่สำเร็จ: " + ex.Message, "นำเข้าค่า", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
        }

        void ReplaceState(AppState ns)
        {
            foreach (PaneView v in Views.ToArray()) { stage.Controls.Remove(v); v.Dispose(); }
            Views.Clear();
            foreach (Split s in Splits) { stage.Controls.Remove(s); s.Dispose(); }
            Splits.Clear();
            splitSig = "";
            St = ns;
            Normalize();
            BuildViews(true);
            RefreshHeaders();
            RebuildList();
            LayoutAll();
            UpdateRail();
            UpdateActive();
            SaveState();
        }

        void ExportState()
        {
            SaveFileDialog dlg = new SaveFileDialog();
            dlg.Title = "สำรองค่า Nightcamp Viewer";
            dlg.FileName = "nightcamp-viewer-backup.json";
            dlg.Filter = "ไฟล์สำรองค่า (*.json)|*.json";
            if (dlg.ShowDialog(this) != DialogResult.OK) return;
            try
            {
                SaveState();
                JavaScriptSerializer js = new JavaScriptSerializer();
                js.MaxJsonLength = int.MaxValue;
                File.WriteAllText(dlg.FileName, js.Serialize(St), Encoding.UTF8);
                Toast("สำรองค่าแล้ว", false);
            }
            catch (Exception ex) { Toast("สำรองไม่สำเร็จ: " + ex.Message, true); }
        }

        void About()
        {
            string rt = "-";
            try { rt = CoreWebView2Environment.GetAvailableBrowserVersionString(); } catch (Exception) { rt = "ไม่พบ WebView2 Runtime"; }
            MessageBox.Show(this,
                "Nightcamp Viewer (WebView2) v" + Version + Environment.NewLine + "เอนจินเบราว์เซอร์ (Edge WebView2): " + rt + Environment.NewLine + Environment.NewLine + "ข้อมูลอยู่ที่: " + Paths.Root,
                "เกี่ยวกับ", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        void PositionToast()
        {
            if (toast == null || stage == null || stage.Width < 100) return;
            int w = Math.Max(UI.S(160), toast.WantedWidth(stage.Width - UI.S(40)));
            int h = UI.S(42);
            toast.SetBounds((stage.Width - w) / 2, stage.Height - UI.S(26) - h, w, h);
        }

        public void Toast(string msg, bool err)
        {
            toast.Pop(msg, err);
            PositionToast();
            toast.Visible = true;
            toast.BringToFront();
            toast.Invalidate();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (focusTimer != null) focusTimer.Dispose();
                if (statTimer != null) statTimer.Dispose();
                if (reloadTimer != null) reloadTimer.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
