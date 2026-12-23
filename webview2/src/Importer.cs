using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using System.Web.Script.Serialization;

namespace NightcampViewer
{
    // อ่านไฟล์สำรองค่าของ Nightcamp Viewer รุ่น Electron (.json) มาใช้ต่อ (ไม่รวมล็อกอิน)
    public static class Importer
    {
        static string Str(Dictionary<string, object> d, string k, string def)
        {
            object o;
            if (d != null && d.TryGetValue(k, out o) && o != null) return Convert.ToString(o);
            return def;
        }

        static int Int(Dictionary<string, object> d, string k, int def)
        {
            object o;
            if (d != null && d.TryGetValue(k, out o) && o != null)
            {
                try { return Convert.ToInt32(o); } catch (Exception) { }
            }
            return def;
        }

        static bool Bool(Dictionary<string, object> d, string k, bool def)
        {
            object o;
            if (d != null && d.TryGetValue(k, out o) && o is bool) return (bool)o;
            return def;
        }

        public static AppState FromOld(string json)
        {
            JavaScriptSerializer js = new JavaScriptSerializer();
            js.MaxJsonLength = int.MaxValue;
            Dictionary<string, object> root = js.DeserializeObject(json) as Dictionary<string, object>;
            if (root == null) throw new Exception("ไฟล์ไม่ใช่ค่าสำรองของ Nightcamp Viewer");
            Dictionary<string, object> st = root;
            object inner;
            if (root.TryGetValue("state", out inner) && inner is Dictionary<string, object>) st = (Dictionary<string, object>)inner;
            object panesObj;
            List<object> arr = new List<object>();
            if (st.TryGetValue("panes", out panesObj) && panesObj is IEnumerable && !(panesObj is string) && !(panesObj is IDictionary))
            {
                foreach (object it in (IEnumerable)panesObj) arr.Add(it);
            }
            if (arr.Count == 0) throw new Exception("ไม่พบรายการจอในไฟล์");

            AppState s = new AppState();
            HashSet<string> seen = new HashSet<string>();
            foreach (object o in arr)
            {
                Dictionary<string, object> pd = o as Dictionary<string, object>;
                if (pd == null) continue;
                Pane p = new Pane();
                string id = Str(pd, "id", "");
                if (!Ids.Valid(id) || seen.Contains(id)) id = Ids.New();
                seen.Add(id);
                p.Id = id;
                p.Name = Str(pd, "name", "จอ");
                p.Url = Str(pd, "url", "https://www.google.com");
                p.Zoom = Math.Max(25, Math.Min(300, Int(pd, "zoom", 100)));
                p.Muted = Bool(pd, "muted", false);
                p.On = Bool(pd, "on", true);
                p.Color = Str(pd, "color", "");
                p.Note = Str(pd, "note", "");
                p.IsLab = Bool(pd, "isLab", false);
                int rm = Int(pd, "reloadMin", 0);
                p.ReloadMin = (rm == 5 || rm == 10 || rm == 15 || rm == 30 || rm == 60 || rm == 120) ? rm : 0;
                s.Panes.Add(p);
            }
            if (s.Panes.Count == 0) throw new Exception("ไม่พบรายการจอในไฟล์");
            string lay = Str(st, "layout", "grid");
            s.Layout = lay == "flex" ? "flex" : "grid";
            string cols = Str(st, "cols", "auto");
            s.Cols = cols;
            s.LabUrl = Str(st, "labUrl", AppState.DefaultLab);
            foreach (Pane p in s.Panes) { if (!p.IsLab) { s.Active = p.Id; s.LastMain = p.Id; break; } }
            return s;
        }
    }
}
