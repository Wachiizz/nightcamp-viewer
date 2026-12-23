using System;
using System.Drawing;
using System.Drawing.Drawing2D;

namespace NightcampViewer
{
    enum Ic { Grid, Single, Flask, Sidebar, Speaker, SpeakerOff, Menu, Refresh, Home, Plus, Minus, Dots, Edit, Power, Trash, Send, Close, Clock }

    // ไอคอนเวกเตอร์วาดเอง (ไม่พึ่งฟอนต์ไอคอน คมชัดทุกขนาดจอ)
    static class Icons
    {
        public static void Draw(Graphics g, Ic ic, Rectangle box, Color color)
        {
            SmoothingMode old = g.SmoothingMode;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float s = Math.Min(box.Width, box.Height);
            float x0 = box.X + (box.Width - s) / 2f;
            float y0 = box.Y + (box.Height - s) / 2f;
            float w = Math.Max(1.4f, s / 11f);
            using (Pen pen = new Pen(color, w))
            using (SolidBrush br = new SolidBrush(color))
            {
                pen.StartCap = LineCap.Round; pen.EndCap = LineCap.Round; pen.LineJoin = LineJoin.Round;
                switch (ic)
                {
                    case Ic.Plus:
                        g.DrawLine(pen, x0 + 0.2f * s, y0 + 0.5f * s, x0 + 0.8f * s, y0 + 0.5f * s);
                        g.DrawLine(pen, x0 + 0.5f * s, y0 + 0.2f * s, x0 + 0.5f * s, y0 + 0.8f * s);
                        break;
                    case Ic.Minus:
                        g.DrawLine(pen, x0 + 0.2f * s, y0 + 0.5f * s, x0 + 0.8f * s, y0 + 0.5f * s);
                        break;
                    case Ic.Close:
                        g.DrawLine(pen, x0 + 0.25f * s, y0 + 0.25f * s, x0 + 0.75f * s, y0 + 0.75f * s);
                        g.DrawLine(pen, x0 + 0.75f * s, y0 + 0.25f * s, x0 + 0.25f * s, y0 + 0.75f * s);
                        break;
                    case Ic.Dots:
                        {
                            float r = Math.Max(1.5f, s * 0.085f);
                            for (int i = 0; i < 3; i++) g.FillEllipse(br, x0 + (0.22f + 0.28f * i) * s - r, y0 + 0.5f * s - r, 2 * r, 2 * r);
                        }
                        break;
                    case Ic.Menu:
                        g.DrawLine(pen, x0 + 0.18f * s, y0 + 0.3f * s, x0 + 0.82f * s, y0 + 0.3f * s);
                        g.DrawLine(pen, x0 + 0.18f * s, y0 + 0.5f * s, x0 + 0.82f * s, y0 + 0.5f * s);
                        g.DrawLine(pen, x0 + 0.18f * s, y0 + 0.7f * s, x0 + 0.82f * s, y0 + 0.7f * s);
                        break;
                    case Ic.Refresh:
                        {
                            RectangleF a = new RectangleF(x0 + 0.17f * s, y0 + 0.17f * s, 0.66f * s, 0.66f * s);
                            g.DrawArc(pen, a, 30, 285);
                            double ang = (30 + 285) * Math.PI / 180.0;
                            float cx = a.X + a.Width / 2f, cy = a.Y + a.Height / 2f, rad = a.Width / 2f;
                            float px = cx + rad * (float)Math.Cos(ang), py = cy + rad * (float)Math.Sin(ang);
                            float tx = -(float)Math.Sin(ang), ty = (float)Math.Cos(ang);
                            float nx = (float)Math.Cos(ang), ny = (float)Math.Sin(ang);
                            float k = s * 0.2f;
                            PointF[] tri = new PointF[] {
                                new PointF(px + tx * k * 0.9f, py + ty * k * 0.9f),
                                new PointF(px + nx * k * 0.75f, py + ny * k * 0.75f),
                                new PointF(px - nx * k * 0.75f, py - ny * k * 0.75f) };
                            g.FillPolygon(br, tri);
                        }
                        break;
                    case Ic.Home:
                        g.DrawLines(pen, new PointF[] { new PointF(x0 + 0.12f * s, y0 + 0.48f * s), new PointF(x0 + 0.5f * s, y0 + 0.14f * s), new PointF(x0 + 0.88f * s, y0 + 0.48f * s) });
                        g.DrawLines(pen, new PointF[] { new PointF(x0 + 0.22f * s, y0 + 0.44f * s), new PointF(x0 + 0.22f * s, y0 + 0.86f * s), new PointF(x0 + 0.78f * s, y0 + 0.86f * s), new PointF(x0 + 0.78f * s, y0 + 0.44f * s) });
                        break;
                    case Ic.Speaker:
                    case Ic.SpeakerOff:
                        {
                            PointF[] body = new PointF[] {
                                new PointF(x0 + 0.1f * s, y0 + 0.38f * s), new PointF(x0 + 0.3f * s, y0 + 0.38f * s), new PointF(x0 + 0.52f * s, y0 + 0.18f * s),
                                new PointF(x0 + 0.52f * s, y0 + 0.82f * s), new PointF(x0 + 0.3f * s, y0 + 0.62f * s), new PointF(x0 + 0.1f * s, y0 + 0.62f * s) };
                            g.FillPolygon(br, body);
                            if (ic == Ic.Speaker)
                            {
                                g.DrawArc(pen, x0 + 0.42f * s, y0 + 0.32f * s, 0.26f * s, 0.36f * s, -50, 100);
                                g.DrawArc(pen, x0 + 0.36f * s, y0 + 0.16f * s, 0.5f * s, 0.68f * s, -50, 100);
                            }
                            else
                            {
                                g.DrawLine(pen, x0 + 0.64f * s, y0 + 0.36f * s, x0 + 0.9f * s, y0 + 0.64f * s);
                                g.DrawLine(pen, x0 + 0.9f * s, y0 + 0.36f * s, x0 + 0.64f * s, y0 + 0.64f * s);
                            }
                        }
                        break;
                    case Ic.Edit:
                        g.DrawLine(pen, x0 + 0.24f * s, y0 + 0.76f * s, x0 + 0.76f * s, y0 + 0.24f * s);
                        g.DrawLine(pen, x0 + 0.15f * s, y0 + 0.88f * s, x0 + 0.5f * s, y0 + 0.88f * s);
                        break;
                    case Ic.Power:
                        g.DrawArc(pen, x0 + 0.17f * s, y0 + 0.2f * s, 0.66f * s, 0.66f * s, -55, 290);
                        g.DrawLine(pen, x0 + 0.5f * s, y0 + 0.1f * s, x0 + 0.5f * s, y0 + 0.5f * s);
                        break;
                    case Ic.Trash:
                        g.DrawLine(pen, x0 + 0.18f * s, y0 + 0.28f * s, x0 + 0.82f * s, y0 + 0.28f * s);
                        g.DrawLine(pen, x0 + 0.4f * s, y0 + 0.18f * s, x0 + 0.6f * s, y0 + 0.18f * s);
                        g.DrawLines(pen, new PointF[] { new PointF(x0 + 0.26f * s, y0 + 0.34f * s), new PointF(x0 + 0.31f * s, y0 + 0.86f * s), new PointF(x0 + 0.69f * s, y0 + 0.86f * s), new PointF(x0 + 0.74f * s, y0 + 0.34f * s) });
                        g.DrawLine(pen, x0 + 0.5f * s, y0 + 0.44f * s, x0 + 0.5f * s, y0 + 0.76f * s);
                        break;
                    case Ic.Send:
                        g.DrawPolygon(pen, new PointF[] { new PointF(x0 + 0.1f * s, y0 + 0.46f * s), new PointF(x0 + 0.9f * s, y0 + 0.12f * s), new PointF(x0 + 0.62f * s, y0 + 0.88f * s), new PointF(x0 + 0.46f * s, y0 + 0.58f * s) });
                        g.DrawLine(pen, x0 + 0.9f * s, y0 + 0.12f * s, x0 + 0.46f * s, y0 + 0.58f * s);
                        break;
                    case Ic.Clock:
                        g.DrawEllipse(pen, x0 + 0.14f * s, y0 + 0.14f * s, 0.72f * s, 0.72f * s);
                        g.DrawLines(pen, new PointF[] { new PointF(x0 + 0.5f * s, y0 + 0.3f * s), new PointF(x0 + 0.5f * s, y0 + 0.5f * s), new PointF(x0 + 0.64f * s, y0 + 0.58f * s) });
                        break;
                    case Ic.Grid:
                        {
                            Rectangle[] q = new Rectangle[] {
                                new Rectangle((int)(x0 + 0.14f * s), (int)(y0 + 0.14f * s), (int)(0.32f * s), (int)(0.32f * s)),
                                new Rectangle((int)(x0 + 0.54f * s), (int)(y0 + 0.14f * s), (int)(0.32f * s), (int)(0.32f * s)),
                                new Rectangle((int)(x0 + 0.14f * s), (int)(y0 + 0.54f * s), (int)(0.32f * s), (int)(0.32f * s)),
                                new Rectangle((int)(x0 + 0.54f * s), (int)(y0 + 0.54f * s), (int)(0.32f * s), (int)(0.32f * s)) };
                            foreach (Rectangle r in q) UI.FillRound(g, r, 2, color);
                        }
                        break;
                    case Ic.Single:
                        UI.StrokeRound(g, new Rectangle((int)(x0 + 0.14f * s), (int)(y0 + 0.2f * s), (int)(0.72f * s), (int)(0.6f * s)), 3, color, w);
                        break;
                    case Ic.Sidebar:
                        UI.StrokeRound(g, new Rectangle((int)(x0 + 0.14f * s), (int)(y0 + 0.2f * s), (int)(0.72f * s), (int)(0.6f * s)), 3, color, w);
                        g.DrawLine(pen, x0 + 0.38f * s, y0 + 0.22f * s, x0 + 0.38f * s, y0 + 0.78f * s);
                        break;
                    case Ic.Flask:
                        g.DrawPolygon(pen, new PointF[] { new PointF(x0 + 0.4f * s, y0 + 0.12f * s), new PointF(x0 + 0.4f * s, y0 + 0.42f * s), new PointF(x0 + 0.16f * s, y0 + 0.84f * s), new PointF(x0 + 0.84f * s, y0 + 0.84f * s), new PointF(x0 + 0.6f * s, y0 + 0.42f * s), new PointF(x0 + 0.6f * s, y0 + 0.12f * s) });
                        g.DrawLine(pen, x0 + 0.34f * s, y0 + 0.12f * s, x0 + 0.66f * s, y0 + 0.12f * s);
                        g.DrawLine(pen, x0 + 0.27f * s, y0 + 0.66f * s, x0 + 0.73f * s, y0 + 0.66f * s);
                        break;
                }
            }
            g.SmoothingMode = old;
        }
    }
}
