using System;
using System.Collections.Generic;
using System.Drawing;

namespace NightcampViewer
{
    public class Cell
    {
        public int C;
        public int R;
        public int RS;
        public int CS;
        public Cell(int c, int r, int rs) { C = c; R = r; RS = rs; CS = 1; }
    }

    public class Plan
    {
        public int Cols;
        public int Rows;
        public List<Cell> Cells;
        public List<int[]> V;   // {k, r0, r1}  เส้นแบ่งแนวตั้งระหว่างคอลัมน์ k กับ k+1
        public List<int[]> H;   // {k, c0, c1}  เส้นแบ่งแนวนอนระหว่างแถว k กับ k+1
        public string Key;

        public Plan()
        {
            Cols = 1; Rows = 1;
            Cells = new List<Cell>();
            V = new List<int[]>();
            H = new List<int[]>();
            Key = "empty";
        }
    }

    public static class LayoutMath
    {
        public static Plan Make(int m, string layout, string cols)
        {
            Plan L = new Plan();
            if (m <= 0) return L;
            if (layout == "flex" && m >= 2)
            {
                L.Cols = 2;
                L.Rows = m - 1;
                L.Cells.Add(new Cell(0, 0, L.Rows));
                for (int i = 1; i < m; i++) L.Cells.Add(new Cell(1, i - 1, 1));
                L.V.Add(new int[] { 0, 0, L.Rows - 1 });
                for (int k = 0; k < L.Rows - 1; k++) L.H.Add(new int[] { k, 1, 1 });
                L.Key = "flex-" + m;
            }
            else
            {
                int auto = m <= 1 ? 1 : (m <= 4 ? 2 : (m <= 9 ? 3 : 4));
                int c;
                if (cols == null || cols == "auto" || !int.TryParse(cols, out c) || c < 1) c = auto;
                if (c > m) c = m;
                int rows = (m + c - 1) / c;
                L.Cols = c;
                L.Rows = rows;
                for (int i = 0; i < m; i++) L.Cells.Add(new Cell(i % c, i / c, 1));
                int vEnd = rows - 1;
                // จอสุดท้ายที่เหลือโดดเดี่ยวในแถวสุดท้าย ให้ขยายเต็มความกว้าง
                if (c > 1 && rows > 1 && m - (rows - 1) * c == 1)
                {
                    L.Cells[m - 1].CS = c;
                    vEnd = rows - 2;
                }
                for (int k = 0; k < c - 1; k++) L.V.Add(new int[] { k, 0, vEnd });
                for (int k = 0; k < rows - 1; k++) L.H.Add(new int[] { k, 0, c - 1 });
                L.Key = "grid-" + c + "x" + rows;
            }
            return L;
        }

        public static SizeSet DefaultSizes(Plan L)
        {
            SizeSet s = new SizeSet();
            s.C = new double[L.Cols];
            s.R = new double[L.Rows];
            for (int i = 0; i < s.C.Length; i++) s.C[i] = 1;
            for (int i = 0; i < s.R.Length; i++) s.R[i] = 1;
            if (L.Key.StartsWith("flex")) { s.C[0] = 2.4; s.C[1] = 1; }
            return s;
        }

        public static bool SizesFit(SizeSet s, Plan L)
        {
            return s != null && s.C != null && s.R != null && s.C.Length == L.Cols && s.R.Length == L.Rows;
        }

        public static void Tracks(int start, int length, double[] fr, int gap, out int[] pos, out int[] size)
        {
            int n = fr.Length;
            double sum = 0;
            for (int i = 0; i < n; i++) sum += fr[i];
            if (sum <= 0) sum = n;
            double avail = length - gap * (n - 1);
            if (avail < n) avail = n;
            pos = new int[n];
            size = new int[n];
            double acc = start;
            for (int i = 0; i < n; i++)
            {
                double w = avail * fr[i] / sum;
                pos[i] = (int)Math.Round(acc);
                size[i] = (int)Math.Round(w);
                acc += w + gap;
            }
        }

        public static Rectangle CellRect(Cell c, int[] cx, int[] cw, int[] ry, int[] rh)
        {
            int x = cx[c.C];
            int y = ry[c.R];
            int lastC = c.C + c.CS - 1;
            int w = cx[lastC] + cw[lastC] - x;
            int last = c.R + c.RS - 1;
            int h = ry[last] + rh[last] - y;
            return new Rectangle(x, y, w, h);
        }
    }
}
