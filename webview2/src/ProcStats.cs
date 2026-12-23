using System;
using System.Collections.Generic;
using System.Diagnostics;

namespace NightcampViewer
{
    // ต้นไม้ process: หา process ลูกทั้งหมดของ process หนึ่ง (เบราว์เซอร์ของแต่ละจอ + renderer + GPU)
    public static class ProcTree
    {
        public static List<uint> Descendants(Dictionary<uint, uint> parentOf, uint root)
        {
            Dictionary<uint, List<uint>> kids = new Dictionary<uint, List<uint>>();
            foreach (KeyValuePair<uint, uint> kv in parentOf)
            {
                List<uint> l;
                if (!kids.TryGetValue(kv.Value, out l)) { l = new List<uint>(); kids[kv.Value] = l; }
                l.Add(kv.Key);
            }
            List<uint> result = new List<uint>();
            HashSet<uint> seen = new HashSet<uint>();
            Queue<uint> q = new Queue<uint>();
            q.Enqueue(root);
            seen.Add(root);
            while (q.Count > 0)
            {
                uint p = q.Dequeue();
                result.Add(p);
                List<uint> c;
                if (kids.TryGetValue(p, out c))
                {
                    foreach (uint k in c) { if (k != 0 && seen.Add(k)) q.Enqueue(k); }
                }
            }
            return result;
        }

        // เปอร์เซ็นต์ CPU ของทั้งเครื่อง (แบบ Task Manager) จากเวลา CPU ที่เพิ่มขึ้น
        public static double CpuPercent(double deltaCpuSeconds, double deltaWallSeconds, int cores)
        {
            if (deltaWallSeconds <= 0 || cores <= 0) return 0;
            double v = deltaCpuSeconds / deltaWallSeconds / cores * 100.0;
            if (v < 0) return 0;
            if (v > 100) return 100;
            return v;
        }
    }

    public class StatResult
    {
        public Dictionary<string, double[]> Pane = new Dictionary<string, double[]>(); // id -> {ramMb, cpu%}
        public double TotalRam;
        public double TotalCpu;
        // ข้อมูลไว้ตรวจสอบเมื่อค่าไม่ขึ้น
        public int ParentMapSize;
        public int SelfTreeCount;
        public int ReadOk;
        public int ReadFail;
        public string FirstError;
    }

    public class StatSampler
    {
        // ตัวอ่านค่าของ process หนึ่งตัว: คืน {ramMb, cpuSec} หรือ null ถ้าอ่านไม่ได้ (เปลี่ยนได้เพื่อทดสอบ)
        public Func<uint, double[]> Reader;

        readonly Dictionary<uint, double> lastCpu = new Dictionary<uint, double>();
        DateTime lastAt = DateTime.MinValue;
        readonly int cores = Environment.ProcessorCount;
        string firstErr;

        public StatSampler() { Reader = DefaultRead; }

        double[] DefaultRead(uint pid)
        {
            double ram, cpu;
            string err;
            bool ok = Native.ReadProc(pid, out ram, out cpu, out err);
            if (err != null && firstErr == null) firstErr = err;
            if (ram <= 0)
            {
                // สำรอง: อ่าน RAM ผ่าน Process class (ไม่ต้องเปิด handle)
                try
                {
                    using (Process p = Process.GetProcessById((int)pid))
                    {
                        ram = p.WorkingSet64 / 1048576.0;
                        if (ram > 0) ok = true;
                    }
                }
                catch (Exception ex) { if (firstErr == null) firstErr = "Process pid " + pid + ": " + ex.Message; }
            }
            return ok ? new double[] { ram, cpu } : null;
        }

        // roots: (id ของจอ, pid ของเบราว์เซอร์จอนั้น)   selfPid: process ของโปรแกรมเอง (ใช้นับรวมทั้งหมด)
        public StatResult Sample(List<KeyValuePair<string, uint>> roots, uint selfPid, Dictionary<uint, uint> parentOf)
        {
            DateTime now = DateTime.UtcNow;
            double dt = lastAt == DateTime.MinValue ? 0 : (now - lastAt).TotalSeconds;
            lastAt = now;
            firstErr = null;
            int ok = 0, fail = 0;
            Dictionary<uint, double[]> cache = new Dictionary<uint, double[]>();
            Func<uint, double[]> get = delegate (uint pid)
            {
                double[] v;
                if (!cache.TryGetValue(pid, out v))
                {
                    double[] r = Reader(pid);
                    if (r == null) { fail++; v = new double[] { 0, 0 }; } else { ok++; v = r; }
                    cache[pid] = v;
                }
                return v;
            };
            Func<uint, double[]> sumTree = delegate (uint root)
            {
                double ram = 0, dcpu = 0;
                foreach (uint pid in ProcTree.Descendants(parentOf, root))
                {
                    double[] v = get(pid);
                    ram += v[0];
                    double prev;
                    if (lastCpu.TryGetValue(pid, out prev)) dcpu += Math.Max(0, v[1] - prev);
                }
                return new double[] { ram, ProcTree.CpuPercent(dcpu, dt, cores) };
            };
            StatResult res = new StatResult();
            foreach (KeyValuePair<string, uint> r in roots) res.Pane[r.Key] = sumTree(r.Value);
            double[] total = sumTree(selfPid);
            res.TotalRam = total[0];
            res.TotalCpu = total[1];
            res.ParentMapSize = parentOf.Count;
            res.SelfTreeCount = ProcTree.Descendants(parentOf, selfPid).Count;
            res.ReadOk = ok;
            res.ReadFail = fail;
            res.FirstError = firstErr;
            lastCpu.Clear();
            foreach (KeyValuePair<uint, double[]> kv in cache) lastCpu[kv.Key] = kv.Value[1];
            return res;
        }
    }
}
