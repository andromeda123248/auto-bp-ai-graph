using System;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;

public static class VisualImportCheck {
    public static void Run() {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        var paths = Directory.GetFiles("Assets", "model*.fbx").OrderBy(p => p).ToArray();
        if (paths.Length == 0) throw new Exception("No FBX assets");
        float offset = 0;
        var group = new GameObject("Imported models");
        foreach (var path in paths) {
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path.Replace((char)92, '/'));
            if (!prefab) throw new Exception("FBX failed to import");
            var model = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            var renderers = model.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0) throw new Exception("No renderers in " + path);
            var box = renderers[0].bounds;
            foreach (var renderer in renderers) box.Encapsulate(renderer.bounds);
            model.transform.position += Vector3.right * (offset - box.min.x);
            model.transform.SetParent(group.transform, true);
            offset += box.size.x * 1.15f;
        }
        var parts = group.GetComponentsInChildren<Renderer>();
        if (parts.Length == 0) throw new Exception("No renderers");
        var bounds = parts[0].bounds;
        foreach (var part in parts) {
            bounds.Encapsulate(part.bounds);
            if (part.sharedMaterials.Any(m => !m || !m.shader || !m.shader.isSupported)) throw new Exception("Missing material or shader");
        }
        var cam = new GameObject("QA Camera").AddComponent<Camera>();
        cam.transform.position = bounds.center + new Vector3(1,2,-3).normalized * Mathf.Max(1,bounds.size.magnitude)*2;
        cam.transform.LookAt(bounds.center); cam.orthographic = true; cam.orthographicSize = Mathf.Max(.01f,bounds.extents.magnitude)*1.15f;
        new GameObject("QA Light").AddComponent<Light>().type = LightType.Directional;
        cam.targetTexture = new RenderTexture(512,512,24);
        cam.Render(); RenderTexture.active=cam.targetTexture;
        var image=new Texture2D(512,512); image.ReadPixels(new Rect(0,0,512,512),0,0); image.Apply();
        File.WriteAllBytes(Path.Combine(Application.dataPath,"../preview.png"), image.EncodeToPNG());
    }
}
