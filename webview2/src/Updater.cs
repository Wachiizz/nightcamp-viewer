using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Net.Security;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace NightcampViewer
{
    // GitHub Releases updater for the WebView2 edition.
    // Release assets: webview2-manifest.json + NightcampViewerWV2-<version>.zip
    static class Updater
    {
        const string Api = "https://api.github.com/repos/Wachiizz/nightcamp-viewer/releases/latest";
        static bool busy;

        public static string CurrentVersion { get { return MainForm.Version; } }

        static bool Newer(string a, string b)
        {
            try { return Version.Parse(a.TrimStart('v').Split('-')[0]) > Version.Parse(b.TrimStart('v').Split('-')[0]); }
            catch (Exception) { return false; }
        }

        static string Get(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) && v != null ? Convert.ToString(v) : "";
        }

        static WebClient Client()
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            WebClient w = new WebClient();
            w.Encoding = Encoding.UTF8;
            w.Headers.Add(HttpRequestHeader.UserAgent, "NightcampViewer/" + CurrentVersion);
            return w;
        }

        public static async void Check(MainForm owner, bool silent)
        {
            if (busy) return;
            busy = true;
            try
            {
                using (WebClient w = Client())
                {
                    string json = await w.DownloadStringTaskAsync(Api);
                    JavaScriptSerializer js = new JavaScriptSerializer();
                    js.MaxJsonLength = int.MaxValue;
                    Dictionary<string, object> rel = (Dictionary<string, object>)js.DeserializeObject(json);
                    string tag = Get(rel, "tag_name").TrimStart('v');
                    if (!Newer(tag, CurrentVersion))
                    {
                        if (!silent) MessageBox.Show(owner, "คุณใช้ Nightcamp Viewer เวอร์ชันล่าสุดแล้ว (v" + CurrentVersion + ")", "ตรวจสอบอัปเดต", MessageBoxButtons.OK, MessageBoxIcon.Information);
                        return;
                    }
                    string manifestUrl = "";
                    object[] assets = rel.ContainsKey("assets") ? (object[])rel["assets"] : new object[0];
                    foreach (object a in assets)
                    {
                        Dictionary<string, object> ad = (Dictionary<string, object>)a;
                        if (Get(ad, "name") == "webview2-manifest.json") manifestUrl = Get(ad, "browser_download_url");
                    }
                    if (manifestUrl == "")
                    {
                        if (!silent) MessageBox.Show(owner, "พบ Release ใหม่แต่ยังไม่มีแพ็ก WebView2 (webview2-manifest.json)", "ตรวจสอบอัปเดต", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                        return;
                    }
                    string mjson = await w.DownloadStringTaskAsync(manifestUrl);
                    Dictionary<string, object> manifest = (Dictionary<string, object>)js.DeserializeObject(mjson);
                    string version = Get(manifest, "version").TrimStart('v');
                    string zipName = Get(manifest, "url");
                    string expected = Get(manifest, "sha256").ToLowerInvariant();
                    if (!Newer(version, CurrentVersion) || zipName == "")
                    {
                        if (!silent) MessageBox.Show(owner, "คุณใช้ Nightcamp Viewer เวอร์ชันล่าสุดแล้ว (v" + CurrentVersion + ")", "ตรวจสอบอัปเดต", MessageBoxButtons.OK, MessageBoxIcon.Information);
                        return;
                    }
                    if (MessageBox.Show(owner, "มี Nightcamp Viewer เวอร์ชันใหม่ v" + version + "\\n\\nดาวน์โหลดและติดตั้งตอนนี้หรือไม่? (โปรแกรมจะปิดและเปิดใหม่ให้เอง)", "มีอัปเดต", MessageBoxButtons.YesNo, MessageBoxIcon.Information) != DialogResult.Yes)
                        return;
                    string zipUrl = new Uri(new Uri(manifestUrl), zipName).ToString();
                    string updates = Path.Combine(Paths.Root, "updates");
                    Directory.CreateDirectory(updates);
                    string zipPath = Path.Combine(updates, "NightcampViewerWV2-" + version + ".zip");
                    string stage = Path.Combine(updates, "stage-" + version);
                    if (File.Exists(zipPath)) File.Delete(zipPath);
                    if (Directory.Exists(stage)) Directory.Delete(stage, true);
                    await w.DownloadFileTaskAsync(new Uri(zipUrl), zipPath);
                    string hash;
                    using (SHA256 sha = SHA256.Create())
                    using (FileStream fs = File.OpenRead(zipPath))
                    {
                        byte[] h = sha.ComputeHash(fs);
                        StringBuilder sb = new StringBuilder();
                        foreach (byte b in h) sb.Append(b.ToString("x2"));
                        hash = sb.ToString();
                    }
                    if (expected != "" && hash != expected)
                    {
                        File.Delete(zipPath);
                        MessageBox.Show(owner, "ไฟล์อัปเดตไม่ตรงกับ SHA-256 ที่ประกาศไว้ — ยกเลิกการอัปเดต", "อัปเดตไม่สำเร็จ", MessageBoxButtons.OK, MessageBoxIcon.Error);
                        return;
                    }
                    ZipFile.ExtractToDirectory(zipPath, stage);
                    if (!File.Exists(Path.Combine(stage, "NightcampViewerWV2.exe")))
                    {
                        MessageBox.Show(owner, "แพ็กอัปเดตไม่สมบูรณ์ (ไม่พบโปรแกรมหลัก)", "อัปเดตไม่สำเร็จ", MessageBoxButtons.OK, MessageBoxIcon.Error);
                        return;
                    }
                    string script = Path.Combine(updates, "apply-update.ps1");
                    File.WriteAllText(script, ApplyScript(Process.GetCurrentProcess().Id, stage, Path.Combine(AppDomain.CurrentDomain.BaseDirectory), version), new UTF8Encoding(true));
                    Process.Start(new ProcessStartInfo("powershell.exe",
                        "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + script + "\"")
                        { UseShellExecute = false, CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden });
                    Application.Exit();
                }
            }
            catch (Exception ex)
            {
                UI.Log("update check failed: " + ex);
                if (!silent) MessageBox.Show(owner, "ตรวจสอบหรืออัปเดตไม่สำเร็จ: " + ex.Message, "อัปเดตไม่สำเร็จ", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
            finally { busy = false; }
        }

        static string Q(string s) { return "'" + (s ?? "").Replace("'", "''") + "'"; }

        static string ApplyScript(int pid, string stage, string appDir, string pendingVersion)
        {
            StringBuilder s = new StringBuilder();
            s.AppendLine("$ErrorActionPreference = 'SilentlyContinue'");
            s.AppendLine("Wait-Process -Id " + pid + " -Timeout 60");
            s.AppendLine("Start-Sleep -Milliseconds 800");
            s.AppendLine("$stage = " + Q(stage));
            s.AppendLine("$app = " + Q(appDir));
            s.AppendLine("$backup = Join-Path $app 'data\\updates\\backup-" + GetSafeVersion(CurrentVersion) + "'");
            s.AppendLine("New-Item -ItemType Directory -Force -Path $backup | Out-Null");
            s.AppendLine("Get-ChildItem -LiteralPath $stage -Recurse -File | ForEach-Object {");
            s.AppendLine("  $rel = $_.FullName.Substring($stage.Length).TrimStart('\\')");
            s.AppendLine("  if ($rel -match '^data(\\\\|$)') { return }");
            s.AppendLine("  $dest = Join-Path $app $rel; $bak = Join-Path $backup $rel");
            s.AppendLine("  New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null");
            s.AppendLine("  New-Item -ItemType Directory -Force -Path (Split-Path $bak) | Out-Null");
            s.AppendLine("  if ((Test-Path -LiteralPath $dest) -and -not (Test-Path -LiteralPath $bak)) { Copy-Item -LiteralPath $dest -Destination $bak -Force }");
            s.AppendLine("  Copy-Item -LiteralPath $_.FullName -Destination $dest -Force");
            s.AppendLine("}");
            s.AppendLine("Start-Process -FilePath (Join-Path $app 'NightcampViewerWV2.exe')");
            s.AppendLine("Start-Sleep -Seconds 10");
            s.AppendLine("if (-not (Get-Process -Name 'NightcampViewerWV2' -ErrorAction SilentlyContinue)) {");
            s.AppendLine("  Get-ChildItem -LiteralPath $backup -Recurse -File | ForEach-Object {");
            s.AppendLine("    $rel = $_.FullName.Substring($backup.Length).TrimStart('\\')");
            s.AppendLine("    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $app $rel) -Force");
            s.AppendLine("  }");
            s.AppendLine("  Start-Process -FilePath (Join-Path $app 'NightcampViewerWV2.exe')");
            s.AppendLine("}");
            s.AppendLine("Start-Sleep -Seconds 2");
            s.AppendLine("Remove-Item -LiteralPath $stage -Recurse -Force");
            return s.ToString();
        }

        static string GetSafeVersion(string v)
        {
            StringBuilder s = new StringBuilder();
            foreach (char c in v) if (char.IsLetterOrDigit(c) || c == '.' || c == '-') s.Append(c);
            return s.ToString();
        }
    }
}
