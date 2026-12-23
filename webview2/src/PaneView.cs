using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace NightcampViewer
{
    // หนึ่งจอ = แถบหัว + หน้าเว็บ WebView2 (เอนจิน Edge) แยกโปรไฟล์/ล็อกอินต่อจอ
    class PaneView : DblPanel
    {
        public Pane P;
        public MainForm Owner;
        public WebView2 Wv;
        public bool Loading;
        public string Error;
        public string CurUrl;
        public int Restarts;
        public int Index;
        public bool InitFailed;
        public double RamMb, Cpu;
        public DateTime LastLoad = DateTime.Now;

        readonly HeaderBar bar;
        readonly DblPanel overlay;
        readonly FlatBtn bOpen;
        readonly ContextMenuStrip menu;
        string pendingUrl;
        int retry;
        bool retrying;
        bool active, dropHot;
        bool startPending;
        string overlayText = "";

        int Bd { get { return UI.S(2); } }
        int HeaderH { get { return UI.S(32); } }

        public PaneView(MainForm owner, Pane p)
        {
            Owner = owner;
            P = p;
            BackColor = UI.Ln;

            bar = new HeaderBar();
            bar.Tip = Owner.Tip;
            bar.ItemClick += OnBarItem;
            bar.BarDown += delegate { Owner.SetActive(P.Id); Owner.DragBegin(this); };
            bar.BarMove += delegate { Owner.DragMove(); };
            bar.BarUp += delegate { Owner.DragEnd(); };
            Controls.Add(bar);

            overlay = new DblPanel();
            overlay.BackColor = Color.FromArgb(8, 12, 24);
            overlay.Paint += OverlayPaint;
            overlay.MouseDown += delegate { Owner.SetActive(P.Id); };
            Controls.Add(overlay);
            bOpen = new FlatBtn();
            bOpen.Label = "เปิดจอนี้";
            bOpen.Primary = true;
            bOpen.Size = new Size(UI.S(120), UI.S(32));
            bOpen.Click += delegate { Owner.TogglePower(this); };
            overlay.Controls.Add(bOpen);

            menu = new ContextMenuStrip();
            menu.Items.Add("แก้ไข / เปลี่ยน URL...", null, delegate { Owner.EditPane(this, false); });
            menu.Items.Add("ส่งบิลด์ไปห้องแล็บ", null, delegate { Owner.SendBuild(this); });
            menu.Items.Add("เปิดในเบราว์เซอร์ภายนอก", null, delegate { OpenExternal(); });
            menu.Items.Add("เปิด / ปิดจอนี้ (ไม่ลบ)", null, delegate { Owner.TogglePower(this); });
            menu.Items.Add("ย้ายไปก่อนหน้า", null, delegate { Owner.MovePane(this, -1); });
            menu.Items.Add("ย้ายไปถัดไป", null, delegate { Owner.MovePane(this, 1); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("ล้างข้อมูลเว็บของจอนี้...", null, delegate { Owner.ClearData(this); });
            menu.Items.Add("ลบจอนี้", null, delegate { Owner.DeletePane(this); });

            Resize += delegate { LayoutChildren(); };
            // ถ้าสั่งเริ่มตอนที่จอยังถูกซ่อนอยู่ (เช่น ห้องแล็บ) ให้รอจนจอแสดงขึ้นจริงแล้วค่อยเริ่ม
            VisibleChanged += delegate { if (startPending && Visible) { startPending = false; Start(); } };
            LayoutChildren();
        }

        // ---------- หน้าตา ----------
        void ApplyBorder()
        {
            BackColor = dropHot ? UI.Blue : (active ? UI.Accent : UI.Ln);
        }

        public void SetActiveVisual(bool a)
        {
            if (active == a) return;
            active = a;
            bar.Active = a;
            bar.Invalidate();
            ApplyBorder();
        }

        public void SetDrop(bool on)
        {
            if (dropHot == on) return;
            dropHot = on;
            ApplyBorder();
        }

        bool IsGame
        {
            get { return (CurUrl ?? P.Url ?? "").IndexOf("nightcamp.app", StringComparison.OrdinalIgnoreCase) >= 0; }
        }

        public void SetStats(double ram, double cpu)
        {
            RamMb = ram;
            Cpu = cpu;
            bar.Stats = Wv == null ? "" : (ram > 0 ? string.Format("{0:N0} MB · {1:0.0}%", ram, cpu) : "— MB");
            bar.Invalidate();
        }

        public void RefreshHeader()
        {
            bar.Title = P.Name;
            bar.Note = P.Note ?? "";
            bar.Number = P.IsLab ? 0 : Index + 1;
            bar.IsLab = P.IsLab;
            bar.Tint = UI.ParseColor(P.Color, UI.Blue);
            bar.Muted = P.Muted;
            bar.Zoom = P.Zoom;
            bar.ShowBuild = IsGame && !P.IsLab;
            bar.HasTimer = P.ReloadMin > 0 && Wv != null;
            if (bar.HasTimer)
            {
                double rem = P.ReloadMin * 60 - (DateTime.Now - LastLoad).TotalSeconds;
                int mins = Math.Max(1, (int)Math.Ceiling(rem / 60.0));
                bar.TimerText = mins + " น.";
            }
            if (Wv == null) bar.Stats = "";
            bar.Invalidate();

            bool showOverlay = (Wv == null) || InitFailed;
            overlay.Visible = showOverlay;
            bOpen.Visible = (Wv == null);
            overlayText = InitFailed
                ? "เริ่ม WebView2 ไม่สำเร็จ" + Environment.NewLine + Environment.NewLine + (Error ?? "") + Environment.NewLine + Environment.NewLine + "ตรวจว่าติดตั้ง Microsoft Edge WebView2 Runtime แล้ว"
                : "จอนี้ปิดอยู่";
            overlay.Invalidate();
            LayoutChildren();
        }

        void OverlayPaint(object sender, PaintEventArgs e)
        {
            Rectangle r = new Rectangle(UI.S(16), UI.S(16), overlay.Width - UI.S(32), overlay.Height - UI.S(32) - (bOpen.Visible ? UI.S(40) : 0));
            TextRenderer.DrawText(e.Graphics, overlayText, UI.MkFont(10f, false), r, UI.Dim,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
        }

        void LayoutChildren()
        {
            int b = Bd, hh = HeaderH;
            int cw = Math.Max(1, Width - 2 * b);
            int ch = Math.Max(1, Height - 2 * b - hh);
            bar.SetBounds(b, b, cw, hh);
            Rectangle body = new Rectangle(b, b + hh, cw, ch);
            if (Wv != null && Wv.Bounds != body) Wv.Bounds = body;
            overlay.Bounds = body;
            bOpen.Location = new Point((body.Width - bOpen.Width) / 2, body.Height / 2 + UI.S(18));
        }

        void OnBarItem(string id, Rectangle r)
        {
            Owner.SetActive(P.Id);
            switch (id)
            {
                case "menu": menu.Show(bar, new Point(r.X, r.Bottom)); break;
                case "home": Navigate(P.Url); break;
                case "reload": Reload(); break;
                case "mute": ToggleMute(); break;
                case "zin": Zoom(10); break;
                case "zout": Zoom(-10); break;
                case "zoom": Zoom(100 - P.Zoom); break;
                case "build": Owner.SendBuild(this); break;
            }
        }

        // ---------- เปิด/ปิด เว็บ ----------
        public void Start()
        {
            if (Wv != null || !P.On) { RefreshHeader(); return; }
            if (!Visible) { startPending = true; RefreshHeader(); return; }   // WebView2 ต้องมีที่เกาะที่มองเห็นอยู่ก่อน
            startPending = false;
            Loading = true;
            Error = null;
            InitFailed = false;
            WebView2 wv;
            try
            {
                wv = new WebView2();
                CoreWebView2CreationProperties props = new CoreWebView2CreationProperties();
                string profileFolder = Path.Combine(Paths.Profiles, P.Id);
                Directory.CreateDirectory(profileFolder);
                props.UserDataFolder = profileFolder;
                wv.CreationProperties = props;
                wv.CoreWebView2InitializationCompleted += OnInit;
                wv.GotFocus += delegate { Owner.FocusEvent(this); };
            }
            catch (Exception ex)
            {
                Error = ex.Message; InitFailed = true; Loading = false;
                UI.Log("create WebView2: " + ex);
                RefreshHeader();
                Owner.OnPaneChanged();
                return;
            }
            Wv = wv;
            Controls.Add(wv);
            LayoutChildren();
            string u = pendingUrl ?? P.Url;
            pendingUrl = null;
            Uri uri;
            if (Uri.TryCreate(u, UriKind.Absolute, out uri)) wv.Source = uri;
            EnsureAsync(wv);
            LastLoad = DateTime.Now;
            RefreshHeader();
            Owner.OnPaneChanged();
        }

        async void EnsureAsync(WebView2 wv)
        {
            try { await wv.EnsureCoreWebView2Async(null); }
            catch (Exception ex)
            {
                Error = ex.Message;
                InitFailed = true;
                Loading = false;
                UI.Log("EnsureCoreWebView2Async: " + ex);
                RefreshHeader();
                Owner.OnPaneChanged();
            }
        }

        void OnInit(object sender, CoreWebView2InitializationCompletedEventArgs e)
        {
            if (!e.IsSuccess)
            {
                Error = e.InitializationException != null ? e.InitializationException.Message : "WebView2 error";
                InitFailed = true;
                Loading = false;
                UI.Log("WebView2 init failed: " + Error);
                RefreshHeader();
                Owner.OnPaneChanged();
                return;
            }
            CoreWebView2 cw = Wv.CoreWebView2;
            try { cw.IsMuted = P.Muted; } catch (Exception) { }
            try { Wv.ZoomFactor = P.Zoom / 100.0; } catch (Exception) { }
            cw.NewWindowRequested += OnNewWindow;
            cw.NavigationStarting += delegate { Loading = true; Error = null; Owner.OnPaneChanged(); };
            cw.NavigationCompleted += OnNavDone;
            cw.SourceChanged += delegate { CurUrl = cw.Source; RefreshHeader(); };
            cw.ProcessFailed += OnProcFailed;
            HookAccelerators();
            RefreshHeader();
            Owner.OnPaneChanged();
            Owner.OnPaneReady(this);
        }

        // คีย์ลัดตอนเคอร์เซอร์อยู่ในหน้าเว็บ: ใช้ตัวจับคีย์ของ WebView2 (ดึงผ่าน reflection จากตัวควบคุม)
        void HookAccelerators()
        {
            try
            {
                FieldInfo fi = typeof(WebView2).GetField("_coreWebView2Controller", BindingFlags.Instance | BindingFlags.NonPublic);
                if (fi == null) return;
                CoreWebView2Controller c = fi.GetValue(Wv) as CoreWebView2Controller;
                if (c != null) c.AcceleratorKeyPressed += OnAccel;
            }
            catch (Exception ex) { UI.Log("accelerator hook: " + ex.Message); }
        }

        void OnAccel(object sender, CoreWebView2AcceleratorKeyPressedEventArgs e)
        {
            if (e.KeyEventKind != CoreWebView2KeyEventKind.KeyDown && e.KeyEventKind != CoreWebView2KeyEventKind.SystemKeyDown) return;
            Keys k = (Keys)e.VirtualKey | Control.ModifierKeys;
            string act = KeyMap.Resolve(k);
            if (act == null) return;
            e.Handled = true;
            Owner.BeginInvoke(new Action(delegate { Owner.RunAction(act); }));
        }

        void OnNewWindow(object sender, CoreWebView2NewWindowRequestedEventArgs e)
        {
            e.Handled = true;   // ลิงก์ที่เปิดหน้าต่างใหม่ ให้เปิดในจอเดิม
            string u = e.Uri;
            if (!string.IsNullOrEmpty(u) && u.StartsWith("http", StringComparison.OrdinalIgnoreCase))
            {
                try { Wv.CoreWebView2.Navigate(u); } catch (Exception) { }
            }
        }

        void OnNavDone(object sender, CoreWebView2NavigationCompletedEventArgs e)
        {
            Loading = false;
            if (!e.IsSuccess && e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
            {
                Error = e.WebErrorStatus.ToString();
                RetryLater();
            }
            else
            {
                Error = null;
                retry = 0;
                LastLoad = DateTime.Now;
            }
            RefreshHeader();
            Owner.OnPaneChanged();
        }

        async void RetryLater()
        {
            if (retrying) return;
            retrying = true;
            try
            {
                int n = ++retry;
                if (n > 30) return;
                int ms = Math.Min(60000, 5000 * (1 << Math.Min(n - 1, 4)));
                await Task.Delay(ms);
                if (!IsDisposed && Wv != null && Error != null && Wv.CoreWebView2 != null) Wv.Reload();
            }
            catch (Exception) { }
            finally { retrying = false; }
        }

        void OnProcFailed(object sender, CoreWebView2ProcessFailedEventArgs e)
        {
            UI.Log("ProcessFailed " + P.Name + ": " + e.ProcessFailedKind);
            if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) RestartLater();
            else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited
                  || e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessUnresponsive)
            {
                Restarts++;
                try { Wv.Reload(); } catch (Exception) { }
                Owner.OnPaneChanged();
            }
        }

        async void RestartLater()
        {
            Restarts++;
            Stop();
            await Task.Delay(1500);
            if (!IsDisposed && P.On) Start();
        }

        public void Stop()
        {
            startPending = false;
            if (Wv != null)
            {
                WebView2 w = Wv;
                Wv = null;
                Controls.Remove(w);
                try { w.Dispose(); } catch (Exception) { }
            }
            Loading = false;
            Error = null;
            InitFailed = false;
            RamMb = 0; Cpu = 0;
            RefreshHeader();
            Owner.OnPaneChanged();
        }

        // ---------- คำสั่ง ----------
        public void Navigate(string url)
        {
            Uri uri;
            if (!Uri.TryCreate(url, UriKind.Absolute, out uri)) return;
            if (Wv == null) { pendingUrl = url; if (P.On) Start(); return; }
            try
            {
                if (Wv.CoreWebView2 != null) Wv.CoreWebView2.Navigate(url);
                else Wv.Source = uri;
            }
            catch (Exception) { }
        }

        // เปิดหน้าใหม่แบบบังคับโหลดใหม่ (กรณีเปลี่ยนแค่ #hash ของห้องแล็บ)
        public async void NavigateFresh(string url)
        {
            if (Wv == null || Wv.CoreWebView2 == null) { Navigate(url); return; }
            try { Wv.CoreWebView2.Navigate("about:blank"); } catch (Exception) { }
            await Task.Delay(400);
            Navigate(url);
        }

        public void Reload()
        {
            if (Wv == null) { if (P.On) Start(); return; }
            LastLoad = DateTime.Now;
            try { if (Wv.CoreWebView2 != null) Wv.Reload(); } catch (Exception) { }
        }

        // รีเฟรชอัตโนมัติตามเวลาที่ตั้งไว้ต่อจอ (เรียกจากตัวจับเวลาของหน้าต่างหลัก)
        public void ReloadTick()
        {
            if (P.ReloadMin > 0 && Wv != null && Wv.CoreWebView2 != null && !Loading
                && (DateTime.Now - LastLoad).TotalMinutes >= P.ReloadMin)
            {
                LastLoad = DateTime.Now;
                try { Wv.Reload(); } catch (Exception) { }
            }
            RefreshHeader();
        }

        public void ToggleMute()
        {
            SetMuted(!P.Muted);
            Owner.SaveState();
        }

        public void SetMuted(bool m)
        {
            P.Muted = m;
            try { if (Wv != null && Wv.CoreWebView2 != null) Wv.CoreWebView2.IsMuted = m; } catch (Exception) { }
            RefreshHeader();
        }

        public void Zoom(int delta)
        {
            P.Zoom = Math.Max(25, Math.Min(300, P.Zoom + delta));
            try { if (Wv != null) Wv.ZoomFactor = P.Zoom / 100.0; } catch (Exception) { }
            RefreshHeader();
            Owner.SaveState();
        }

        public void OpenExternal()
        {
            try { Process.Start(new ProcessStartInfo(CurUrl ?? P.Url) { UseShellExecute = true }); } catch (Exception) { }
        }

        public async Task<string> Eval(string js)
        {
            if (Wv == null || Wv.CoreWebView2 == null) return null;
            return await Wv.CoreWebView2.ExecuteScriptAsync(js);
        }

        public bool OwnsFocus(IntPtr f)
        {
            if (Wv == null || !Wv.IsHandleCreated) return false;
            IntPtr h = Wv.Handle;
            return f == h || Native.IsChild(h, f);
        }

        public uint BrowserPid()
        {
            try { if (Wv != null && Wv.CoreWebView2 != null) return Wv.CoreWebView2.BrowserProcessId; } catch (Exception) { }
            return 0;
        }

        public string StatusText()
        {
            if (!P.On || Wv == null) return "ออฟไลน์";
            if (InitFailed) return "เริ่มไม่สำเร็จ";
            if (Error != null) return "โหลดไม่สำเร็จ";
            if (Loading) return "กำลังโหลด";
            return "ออนไลน์";
        }

        public Color StatusColor()
        {
            if (!P.On || Wv == null) return UI.Dim;
            if (InitFailed || Error != null) return UI.Red;
            if (Loading) return UI.Amber;
            return UI.Green;
        }
    }
}
