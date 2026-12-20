using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;

namespace P220Primrose
{
    // Annunciator test during the cockpit start-up. It starts with the boot picture (after the first throttle input, not
    // while the displays wait for it). The flight warning computer lights both strips from left to right, holds them and
    // releases them, each lamp a few hundredths of a second off its neighbour. The game keeps driving its own lamps
    // underneath: whatever it sets during the test is what each lamp goes back to.
    public partial class P220Panel
    {
        private const float LampsOn = 3.00f, LampsOff = 4.35f, TestEnd = 5.20f;      // seconds after the boot picture starts

        private class TestLamp { public float on, off; public Behaviour img; public bool game, wrote; }

        // lamp, delay on (s), delay off (s)
        private static readonly Dictionary<string, float[]> Relays = new Dictionary<string, float[]>
        {
            { "crit_FIRE 1",   new[] { 0.00f, 0.03f } }, { "crit_FIRE 2",   new[] { 0.05f, 0.01f } },
            { "crit_MISSILE",  new[] { 0.08f, 0.09f } }, { "crit_GEAR",     new[] { 0.14f, 0.06f } },
            { "crit_STALL",    new[] { 0.17f, 0.15f } }, { "crit_FUEL",     new[] { 0.23f, 0.12f } },
            { "crit_HYD",      new[] { 0.26f, 0.21f } }, { "crit_ELEC",     new[] { 0.32f, 0.18f } },
            { "lamp_GEAR DN",  new[] { 0.10f, 0.11f } }, { "lamp_FLAP",     new[] { 0.14f, 0.16f } },
            { "lamp_SPD BRK",  new[] { 0.19f, 0.14f } }, { "lamp_REV",      new[] { 0.22f, 0.22f } },
            { "lamp_BRAKE",    new[] { 0.28f, 0.19f } }, { "lamp_ATHR",     new[] { 0.36f, 0.30f } },
            { "lamp_JAMMER",   new[] { 0.21f, 0.24f } }, { "lamp_LASER",    new[] { 0.26f, 0.28f } },
            { "lamp_BAY",      new[] { 0.29f, 0.26f } }, { "lamp_APU",      new[] { 0.41f, 0.33f } },
            { "lamp_ANTI ICE", new[] { 0.46f, 0.37f } },
        };

        private readonly Dictionary<string, TestLamp> testLamps = new Dictionary<string, TestLamp>();
        private FieldInfo bootingField;
        private Transform bootPicture;
        private float testTime = -1f;      // -1 = no test running
        private bool testDone, testFailed;

        private bool Booting()
        {
            if (bootingField == null)
            {
                var t = R.T("BootHandler");
                if (t != null) bootingField = t.GetField("IsBooting", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                if (bootingField == null) return false;
            }
            return (bool)bootingField.GetValue(null);
        }

        private void LateUpdate()
        {
            if (testFailed) return;
            try { RunTest(); }
            catch (Exception e)
            {
                testFailed = true; EndTest();
                Plugin.Log.LogWarning("P220 lamp test stopped: " + e);
            }
        }

        private void RunTest()
        {
            bool booting = aircraft != null && Booting();
            if (!booting) { if (testTime >= 0f) EndTest(); testDone = false; return; }
            if (testDone) return;
            if (testTime < 0f)
            {
                if (bootPicture == null)
                {
                    var strip = GameObject.Find("P220Annun");
                    if (strip == null || strip.transform.parent == null) return;
                    bootPicture = strip.transform.parent.Find("BootScreen/BootVideo");
                    if (bootPicture == null) return;
                }
                if (!bootPicture.gameObject.activeInHierarchy) return;      // still waiting for the throttle
                ScanLamps(); testLamps.Clear();
                foreach (var kv in lamps)
                {
                    float[] d;
                    if (kv.Value == null || !Relays.TryGetValue(kv.Key, out d)) continue;
                    testLamps[kv.Key] = new TestLamp { on = LampsOn + d[0], off = LampsOff + d[1], img = kv.Value, game = kv.Value.enabled, wrote = kv.Value.enabled };
                }
                testTime = 0f;
                Plugin.Log.LogInfo("P220 start-up test: " + testLamps.Count + " lamps");
            }
            if (Time.timeScale > 0f) testTime += Time.unscaledDeltaTime;
            foreach (var l in testLamps.Values)
            {
                if (l.img == null) continue;
                if (l.img.enabled != l.wrote) l.game = l.img.enabled;       // the game changed it since the last frame
                bool want = testTime >= l.on && testTime < l.off || testTime < LampsOn && l.game;
                if (l.img.enabled != want) l.img.enabled = want;
                l.wrote = want;
            }
            if (testTime >= TestEnd) { EndTest(); testDone = true; }
        }

        // while the test runs the panel's own lamps only record what they should show afterwards
        private bool TestHolds(string name, bool on)
        {
            TestLamp l;
            if (testTime < 0f || !testLamps.TryGetValue(name, out l)) return false;
            l.game = on;
            return true;
        }

        private void EndTest()
        {
            foreach (var l in testLamps.Values) if (l.img != null) l.img.enabled = l.game;
            testLamps.Clear(); testTime = -1f;
        }
    }
}
