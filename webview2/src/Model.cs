using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace NightcampViewer
{
    public class Pane
    {
        public string Id;
        public string Name;
        public string Url;
        public int Zoom;
        public bool Muted;
        public bool On;
        public string Color;
        public string Note;
        public bool IsLab;
        public int ReloadMin;

        public Pane()
        {
            Id = "";
            Name = "";
            Url = "https://play.nightcamp.app/";
            Zoom = 100;
            Muted = false;
            On = true;
            Color = "";
            Note = "";
            IsLab = false;
            ReloadMin = 0;
        }
    }

    public class SizeSet
    {
        public double[] C;
        public double[] R;
        public SizeSet() { C = new double[0]; R = new double[0]; }
    }

    public class AppState
    {
        public const string DefaultLab = "https://jamesmer.jamessarutj.workers.dev/lab/";

        public List<Pane> Panes;
        public string Layout;
        public string Cols;
        public string Mode;
        public string PrevMode;
        public string Active;
        public string LastMain;
        public int SideW;
        public bool SideHidden;
        public string LabUrl;
        public Dictionary<string, SizeSet> Sizes;
        public int WinX;
        public int WinY;
        public int WinW;
        public int WinH;
        public bool WinMax;

        public AppState()
        {
            Panes = new List<Pane>();
            Layout = "grid";
            Cols = "auto";
            Mode = "grid";
            PrevMode = "grid";
            Active = "";
            LastMain = "";
            SideW = 264;
            SideHidden = false;
            LabUrl = DefaultLab;
            Sizes = new Dictionary<string, SizeSet>();
            WinX = -1;
            WinY = -1;
            WinW = 1500;
            WinH = 900;
            WinMax = false;
        }
    }

    public static class Ids
    {
        public static string New()
        {
            return Guid.NewGuid().ToString("N").Substring(0, 8);
        }

        public static bool Valid(string id)
        {
            return !string.IsNullOrEmpty(id) && Regex.IsMatch(id, "^[A-Za-z0-9]{3,16}$");
        }
    }
}
