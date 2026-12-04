using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

[InitializeOnLoad]
public static class AutoBPPrototypePreview {
    const string Pending = "AutoBPPrototypePreview.pending";
    static AutoBPPrototypePreview() { EditorApplication.update += Check; }
    public static void Open() {
        var scene = EditorBuildSettings.scenes.First(s => s.enabled);
        EditorSceneManager.OpenScene(scene.path);
        SessionState.SetBool(Pending, true);
        EditorApplication.isPlaying = true;
    }
    static void Check() {
        const string request = "Library/auto-bp-play-request";
        if (File.Exists(request) && !EditorApplication.isCompiling && !EditorApplication.isUpdating) {
            File.Delete(request);
            if (EditorApplication.isPlaying) SessionState.SetBool(Pending, true);
            else if (!EditorApplication.isPlayingOrWillChangePlaymode) {
                if (UnityEngine.SceneManagement.SceneManager.GetActiveScene().isDirty &&
                    !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
                Open();
            }
        }
        if (!SessionState.GetBool(Pending,false) || !EditorApplication.isPlaying || Time.frameCount < 15) return;
        SessionState.SetBool(Pending,false);
        if (!Camera.allCameras.Any(camera => camera.enabled && camera.targetTexture == null)) {
            Debug.LogError("Auto BP: в запущенной сцене нет активной игровой камеры.");
            return;
        }
        var type = TypeCache.GetTypesDerivedFrom<EditorWindow>().First(t => t.FullName == "UnityEditor.DeviceSimulation.SimulatorWindow");
        EditorWindow.GetWindow(type).Focus();
        File.WriteAllText("Temp/preview-ready.txt", UnityEngine.SceneManagement.SceneManager.GetActiveScene().path);
    }
}
