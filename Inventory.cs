// x64 .NET Framework helper. Only request Lenovo's video card inventory.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using Lenovo.LdeApi.Client;
using Lenovo.LdeApi.Core.Enums;
using Lenovo.LdeApi.Core.Wrapper;

public static class Inventory
{
    public static int Main()
    {
        try
        {
            string dir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                @"Lenovo\Vantage\Addins\LenovoHardwareScanAddin\4.12.26080.15");
            Environment.CurrentDirectory = dir;
            if (!AppDomain.CurrentDomain.IsDefaultAppDomain())
            {
                Assembly.LoadFrom(Path.Combine(dir, "LdeApi.Client.dll"));
                return Query();
            }

            if (Process.GetProcessesByName("LdeApi.Server").Length != 0) return 4;
            string exe = Assembly.GetExecutingAssembly().Location;
            // Let the Lenovo client resolve its dependencies in the installed add-in.
            var setup = new AppDomainSetup {
                ApplicationBase = dir, ConfigurationFile = exe + ".config"
            };
            var domain = AppDomain.CreateDomain("Inventory", null, setup);
            return domain.ExecuteAssembly(exe);
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
    }

    private static int Query()
    {
        string logs = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "LegionPcieGuardian", "Inventory");
        Directory.CreateDirectory(logs);
        using (var api = new LdeApiClient(logs, new LdeApiLogger(), null,
            ServerInitMode.AsParentProcess, Process.GetCurrentProcess().ProcessName))
        {
            const string video = "lde_module_video_card";
            var available = api.GetAvailableModules().GetAwaiter().GetResult().Modules;
            if (!available.Contains(video)) return 2;
            var modules = api.LoadModules(new[] { video }, true).GetAwaiter().GetResult();
            bool found = false;
            foreach (var module in modules)
            {
                if (module.Name != "VIDEO_CARD" || module.Devices == null) continue;
                foreach (var device in module.Devices)
                {
                    Console.WriteLine(device.Name);
                    if (!String.IsNullOrWhiteSpace(device.Name)) found = true;
                }
            }
            return found ? 0 : 3;
        }
    }
}
