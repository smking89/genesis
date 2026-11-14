using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Oxide.Core;
using Oxide.Plugins;

namespace Oxide.Plugins
{
    [Info("KobaGenesisBridge", "KOBA.GAMES", "1.0.0")]
    [Description("Forwards declared-AI GENESIS public-visibility telemetry batches to KobaCore.PublishLiveEvent.")]
    public class KobaGenesisBridge : RustPlugin
    {
        private Configuration config;
        private string inboxPath;
        private string archivePath;
        private string failedPath;
        private long processedBatches;
        private long publishedEvents;

        #region Configuration

        private class Configuration
        {
            [JsonProperty("Inbox directory")] public string Inbox = "KobaGenesis/inbox";
            [JsonProperty("Archive directory")] public string Archive = "KobaGenesis/archive";
            [JsonProperty("Failed directory")] public string Failed = "KobaGenesis/failed";
            [JsonProperty("KobaCore plugin name")] public string KobaCorePlugin = "KobaCore";
            [JsonProperty("Telemetry namespace")] public string Namespace = "koba_genesis";
            [JsonProperty("Maximum batches per scan")] public int MaxBatches = 20;
            [JsonProperty("Verbose logging")] public bool Verbose = false;
        }

        protected override void LoadDefaultConfig()
        {
            config = new Configuration();
            PrintWarning("Created the default KobaGenesisBridge configuration.");
        }

        protected override void LoadConfig()
        {
            base.LoadConfig();
            try
            {
                config = Config.ReadObject<Configuration>() ?? new Configuration();
            }
            catch (Exception ex)
            {
                PrintWarning($"Invalid KobaGenesisBridge configuration ({ex.Message}); using defaults.");
                config = new Configuration();
            }
            if (string.IsNullOrEmpty(config.Inbox)) config.Inbox = "KobaGenesis/inbox";
            if (string.IsNullOrEmpty(config.Archive)) config.Archive = "KobaGenesis/archive";
            if (string.IsNullOrEmpty(config.Failed)) config.Failed = "KobaGenesis/failed";
            if (string.IsNullOrEmpty(config.KobaCorePlugin)) config.KobaCorePlugin = "KobaCore";
            if (string.IsNullOrEmpty(config.Namespace)) config.Namespace = "koba_genesis";
            if (config.MaxBatches < 1) config.MaxBatches = 20;
            SaveConfig();
        }

        #endregion

        #region Telemetry contract

        private class TelemetryBatch
        {
            [JsonProperty("schema_version")] public int SchemaVersion;
            [JsonProperty("source")] public string Source = "";
            [JsonProperty("namespace")] public string Namespace = "";
            [JsonProperty("batch_id")] public string BatchId = "";
            [JsonProperty("published_at")] public string PublishedAt = "";
            [JsonProperty("events")] public List<TelemetryEvent> Events = new List<TelemetryEvent>();
        }

        private class TelemetryEvent
        {
            [JsonProperty("event")] public string Event = "";
            [JsonProperty("event_aliases")] public List<string> EventAliases = new List<string>();
            [JsonProperty("event_type")] public string EventType = "";
            [JsonProperty("tick")] public int Tick;
            [JsonProperty("actor")] public string Actor = "";
            [JsonProperty("target")] public string Target = "";
            [JsonProperty("server_id")] public string ServerId = "";
            [JsonProperty("zone_id")] public string ZoneId = "";
            [JsonProperty("payload")] public Dictionary<string, object> Payload = new Dictionary<string, object>();
            [JsonProperty("visibility")] public string Visibility = "";
        }

        #endregion

        #region Lifecycle and scanning

        private void OnServerInitialized()
        {
            LoadConfig();
            var data = Interface.Oxide.DataDirectory;
            inboxPath = Path.Combine(data, config.Inbox);
            archivePath = Path.Combine(data, config.Archive);
            failedPath = Path.Combine(data, config.Failed);
            Directory.CreateDirectory(inboxPath);
            Directory.CreateDirectory(archivePath);
            Directory.CreateDirectory(failedPath);
            permission.RegisterPermission("koba.genesis.admin", this);
            timer.Every(2f, ScanInbox);
            Puts($"KobaGenesisBridge ready: watching {inboxPath} for public-visibility GENESIS batches.");
        }

        private void ScanInbox()
        {
            try
            {
                var files = Directory.GetFiles(inboxPath, "*.json")
                    .OrderBy(path => Path.GetFileName(path), StringComparer.Ordinal)
                    .Take(config.MaxBatches)
                    .ToList();
                foreach (var file in files)
                {
                    ProcessFile(file);
                }
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisBridge scan failed: {ex.Message}");
            }
        }

        private void ProcessFile(string file)
        {
            TelemetryBatch batch;
            try
            {
                batch = JsonConvert.DeserializeObject<TelemetryBatch>(File.ReadAllText(file));
            }
            catch (Exception ex)
            {
                Quarantine(file, $"invalid JSON: {ex.Message}");
                return;
            }
            if (batch == null
                || batch.SchemaVersion != 1
                || !string.Equals(batch.Source, "koba_genesis", StringComparison.Ordinal)
                || batch.Events == null)
            {
                Quarantine(file, "unsupported batch envelope");
                return;
            }

            try
            {
                var published = PublishBatch(batch);
                MoveTo(file, archivePath);
                processedBatches++;
                publishedEvents += published;
                if (config.Verbose)
                {
                    Puts($"[KOBA Live] genesis batch {batch.BatchId}: {published} public-visibility event(s).");
                }
            }
            catch (Exception ex)
            {
                Quarantine(file, $"publish failed: {ex.Message}");
            }
        }

        private int PublishBatch(TelemetryBatch batch)
        {
            var core = plugins.Find(config.KobaCorePlugin);
            var published = 0;
            foreach (var item in batch.Events)
            {
                if (item == null
                    || string.IsNullOrEmpty(item.Event)
                    || !string.Equals(item.Visibility, "public", StringComparison.Ordinal))
                {
                    continue;
                }

                var payload = item.Payload == null
                    ? new Dictionary<string, object>()
                    : new Dictionary<string, object>(item.Payload);
                var eventName = CanonicalEventName(item.Event);
                payload["event"] = eventName;
                payload["event_aliases"] = item.EventAliases ?? new List<string>();
                payload["event_type"] = item.EventType;
                payload["tick"] = item.Tick;
                payload["actor"] = item.Actor;
                payload["target"] = item.Target;
                payload["server_id"] = item.ServerId;
                payload["zone_id"] = item.ZoneId;
                payload["batch_id"] = batch.BatchId;
                payload["source"] = "koba_genesis";
                payload["declared_ai"] = true;

                if (core != null)
                {
                    core.Call("PublishLiveEvent", config.Namespace, eventName, payload);
                }
                else
                {
                    // Keep the documented fallback used by the other KOBA plugins.
                    plugins.CallHook("PublishLiveEvent", config.Namespace, eventName, payload);
                }
                published++;
            }
            return published;
        }

        private static string CanonicalEventName(string eventName)
        {
            if (eventName.StartsWith("KOBA_ETERNAL_", StringComparison.Ordinal))
            {
                return "GENESIS_" + eventName.Substring("KOBA_ETERNAL_".Length);
            }
            if (eventName.StartsWith("KOBA_GENESIS_", StringComparison.Ordinal))
            {
                return "GENESIS_" + eventName.Substring("KOBA_GENESIS_".Length);
            }
            return eventName;
        }

        private void Quarantine(string file, string reason)
        {
            PrintWarning($"KobaGenesisBridge rejected {Path.GetFileName(file)}: {reason}");
            try
            {
                MoveTo(file, failedPath);
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisBridge could not quarantine {Path.GetFileName(file)}: {ex.Message}");
            }
        }

        private static void MoveTo(string file, string directory)
        {
            var name = Path.GetFileNameWithoutExtension(file);
            var extension = Path.GetExtension(file);
            var stamp = DateTime.UtcNow.ToString("yyyyMMddHHmmssfff", CultureInfo.InvariantCulture);
            var destination = Path.Combine(directory, $"{name}-{stamp}{extension}");
            var suffix = 1;
            while (File.Exists(destination))
            {
                destination = Path.Combine(directory, $"{name}-{stamp}-{suffix++}{extension}");
            }
            Directory.CreateDirectory(directory);
            File.Move(file, destination);
        }

        #endregion

        #region Commands

        [ConsoleCommand("koba.genesis.status")]
        private void CmdStatus(ConsoleSystem.Arg arg)
        {
            var player = arg.Player();
            if (player != null && !permission.UserHasPermission(player.UserIDString, "koba.genesis.admin"))
            {
                return;
            }
            var message = $"KobaGenesisBridge: {processedBatches} batch(es), {publishedEvents} event(s), inbox {inboxPath}";
            if (player != null) SendReply(player, message);
            else Puts(message);
        }

        [ConsoleCommand("koba.genesis.scan")]
        private void CmdScan(ConsoleSystem.Arg arg)
        {
            var player = arg.Player();
            if (player != null && !permission.UserHasPermission(player.UserIDString, "koba.genesis.admin"))
            {
                return;
            }
            ScanInbox();
            var message = $"KobaGenesisBridge: scan complete ({processedBatches} batch(es), {publishedEvents} event(s)).";
            if (player != null) SendReply(player, message);
            else Puts(message);
        }

        #endregion
    }
}
