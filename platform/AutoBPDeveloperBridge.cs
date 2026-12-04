using System.IO;
using System;
using System.Linq;
using UnityEditor;
using UnityEngine;

[InitializeOnLoad]
internal static class AutoBPDeveloperBridge
{
    static AutoBPDeveloperBridge()
    {
        if (!Application.isBatchMode || Environment.GetEnvironmentVariable("UNITY_MCP_ALLOW_BATCH") == "1")
            EditorApplication.update += Connect;
    }

    static void Connect()
    {
        if (EditorApplication.isCompiling || EditorApplication.isUpdating)
            return;
        var host = AppDomain.CurrentDomain.GetAssemblies()
            .Select(a => a.GetType("MCPForUnity.Editor.Services.Transport.Transports.StdioBridgeHost"))
            .FirstOrDefault(t => t != null);
        if (host == null)
        {
            EditorApplication.update -= Connect;
            if (!SessionState.GetBool("AutoBP.McpResolve", false))
            {
                SessionState.SetBool("AutoBP.McpResolve", true);
                UnityEditor.PackageManager.Client.Resolve();
            }
            return;
        }
        var running = host.GetProperty("IsRunning");
        if (!(bool)running.GetValue(null))
            host.GetMethod("Start", Type.EmptyTypes).Invoke(null, null);
        if ((bool)running.GetValue(null))
        {
            EditorApplication.update -= Connect;
            EditorApplication.update += CheckFinished;
            File.WriteAllText("Library/AutoBPDeveloperPort", host.GetMethod("GetCurrentPort").Invoke(null, null).ToString());
        }
    }
    static void CheckFinished()
    {
        if (File.Exists("Library/AutoBPDeveloperFinished"))
        {
            File.Delete("Library/AutoBPDeveloperFinished");
            EditorApplication.Exit(0);
        }
    }
}
