using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;

public static class AutoBPProductionBuild
{
    public static void Run()
    {
        var args = Environment.GetCommandLineArgs();
        var outputArg = Array.IndexOf(args, "-autoBPOutput");
        if (outputArg < 0 || outputArg + 1 >= args.Length)
            throw new ArgumentException("Missing -autoBPOutput");
        if (args.Contains("-autoBPSimulator")) PlayerSettings.iOS.sdkVersion = iOSSdkVersion.SimulatorSDK;
        var scenes = EditorBuildSettings.scenes.Where(scene => scene.enabled).Select(scene => scene.path).ToArray();
        if (scenes.Length == 0) throw new InvalidOperationException("No enabled scenes in Build Settings");
        var options = new BuildPlayerOptions {
            scenes = scenes, locationPathName = args[outputArg + 1], target = EditorUserBuildSettings.activeBuildTarget,
            options = BuildOptions.Development
        };
        var report = BuildPipeline.BuildPlayer(options);
        if (report.summary.result != BuildResult.Succeeded)
            throw new InvalidOperationException("Build failed: " + report.summary.result);
    }
}

