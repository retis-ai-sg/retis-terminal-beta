// Retis MAS Manager's start at login on Windows. Windows' startup list names the program a Run value starts and its
// publisher from the program's version information, so a start of the bundled Python showed pythonw.exe with no
// publisher. This small program carries the name and publisher: it starts the MAS Manager with the app's own Python
// and no window (python\RetisRuntimeW.exe, the bundled pythonw.exe under a Retis name and version information, so Task
// Manager and Windows' firewall name Retis Terminal too), and exits. The manager keeps running on its own.
//
// Written for the C# 5 compiler that ships with .NET Framework 4.8 on every Windows 10 and 11. The build adds the
// version attributes (RetisMASManager.version.cs, from the app's version):
//   csc /target:winexe /win32icon:RetisTerminal.ico /out:RetisMASManager.exe RetisMASManager.cs RetisMASManager.version.cs
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;

[assembly: AssemblyTitle("Retis MAS Manager")]
[assembly: AssemblyProduct("Retis MAS Manager")]
[assembly: AssemblyCompany("Retis AI Pte Ltd")]

namespace Retis
{
    public static class MasManagerLogin
    {
        /// The command it runs: the app's windowless Python with kit\retis_desktop.py manager, from the folder this
        /// program is in. Public so the build can check it in the compiled program.
        public static ProcessStartInfo Command(string app)
        {
            var start = new ProcessStartInfo(Path.Combine(app, "python", "RetisRuntimeW.exe"),
                                             Quote(Path.Combine(app, "kit", "retis_desktop.py")) + " manager");
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WorkingDirectory = app;
            return start;
        }

        static string Quote(string path)
        {
            return "\"" + path + "\"";
        }

        static int Main()
        {
            string app = AppDomain.CurrentDomain.BaseDirectory;
            ProcessStartInfo start = Command(app);
            // A removed or half-updated app: nothing to start, and nothing shown at login.
            if (!File.Exists(start.FileName) || !File.Exists(Path.Combine(app, "kit", "retis_desktop.py")))
                return 1;
            Process.Start(start);
            return 0;
        }
    }
}
