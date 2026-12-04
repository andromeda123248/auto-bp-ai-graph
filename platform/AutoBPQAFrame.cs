using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

[InitializeOnLoad]
public static class AutoBPQAFrame
{
    const string Pending = "AutoBP.CaptureQAFrame";
    static RenderTexture target;
    static int configuredFrame;
    static AutoBPQAFrame() { EditorApplication.update += Capture; }

    public static void Run()
    {
        EditorSceneManager.OpenScene(EditorBuildSettings.scenes.First(s => s.enabled).path);
        SessionState.SetBool(Pending, true);
        EditorApplication.EnterPlaymode();
    }

    static void Capture()
    {
        if (!SessionState.GetBool(Pending, false) || !EditorApplication.isPlaying || Time.frameCount < 15) return;
        try
        {
            var camera = Camera.main ?? Camera.allCameras.First(c => c.enabled && c.targetTexture == null);
            if (target == null)
            {
                target = RenderTexture.GetTemporary(540, 960, 24);
                camera.targetTexture = target;
                camera.aspect = 540f / 960f;
                configuredFrame = Time.frameCount;
                return;
            }
            if (Time.frameCount <= configuredFrame + 1) return;
            SessionState.EraseBool(Pending);
            camera.Render();
            RenderTexture.active = target;
            var pixels = new Texture2D(540, 960, TextureFormat.RGB24, false);
            pixels.ReadPixels(new Rect(0, 0, 540, 960), 0, 0);
            pixels.Apply();
            File.WriteAllBytes(Path.Combine(Application.dataPath, "../../qa-frame.png"), pixels.EncodeToPNG());
            camera.targetTexture = null;
            RenderTexture.active = null;
            RenderTexture.ReleaseTemporary(target);
            EditorApplication.Exit(0);
        }
        catch (Exception ex) { SessionState.EraseBool(Pending); Debug.LogException(ex); EditorApplication.Exit(1); }
    }
}
