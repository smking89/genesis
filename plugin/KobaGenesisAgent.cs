using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Oxide.Core;
using Oxide.Plugins;
using UnityEngine;

namespace Oxide.Plugins
{
    [Info("KobaGenesisAgent", "KOBA.GAMES", "1.0.1")]
    [Description("Reads declared-AI GENESIS snapshots and reconciles lightweight server-side avatars.")]
    public class KobaGenesisAgent : RustPlugin
    {
        private Configuration config;
        private string snapshotPath;
        private string actionReceiptPath;
        private DateTime lastWriteUtc = DateTime.MinValue;
        private readonly Dictionary<string, Avatar> avatars = new Dictionary<string, Avatar>();
        private readonly Dictionary<string, BridgePlayer> bridgePlayers = new Dictionary<string, BridgePlayer>();
        private readonly HashSet<string> executedActions = new HashSet<string>();
        private readonly System.Random random = new System.Random(7331);

        private class Configuration
        {
            [JsonProperty("Enabled")] public bool Enabled = false;
            [JsonProperty("Snapshot file")] public string SnapshotFile = "KobaGenesis/adapter.json";
            [JsonProperty("Server id")] public string ServerId = "na-main";
            [JsonProperty("Avatar prefab")] public string Prefab = "assets/prefabs/npc/scientist/scientist.prefab";
            [JsonProperty("Spawn x")] public float SpawnX = 0f;
            [JsonProperty("Spawn y")] public float SpawnY = 1f;
            [JsonProperty("Spawn z")] public float SpawnZ = 0f;
            [JsonProperty("Spawn radius")] public float SpawnRadius = 40f;
            [JsonProperty("Maximum avatars")] public int MaxAvatars = 32;
            [JsonProperty("Movement meters per second")] public float MoveSpeed = 1.5f;
            [JsonProperty("Chat prefix")] public string ChatPrefix = "[AI] ";
            [JsonProperty("show_ai_tag")] public bool ShowAiTag = false;
            [JsonProperty("Execute adaptive actions")] public bool ExecuteAdaptiveActions = false;
            [JsonProperty("Max action distance")] public float MaxActionDistance = 6f;
            [JsonProperty("Expansion prefab")] public string ExpansionPrefab = "assets/prefabs/building core/foundation/foundation.prefab";
            [JsonProperty("Executor owner id")] public ulong ExecutorOwnerId = 0;
            [JsonProperty("Authorized base owner ids")] public List<ulong> AuthorizedBaseOwnerIds = new List<ulong>();
            [JsonProperty("Allow unowned structures")] public bool AllowUnownedStructures = false;
            [JsonProperty("Action receipt file")] public string ActionReceiptFile = "KobaGenesis/action-receipts.jsonl";
            [JsonProperty("Verbose")] public bool Verbose = false;
        }

        private class SnapshotEnvelope
        {
            [JsonProperty("schema_version")] public int SchemaVersion;
            [JsonProperty("snapshot")] public Snapshot Snapshot;
            [JsonProperty("events")] public List<BridgeEvent> Events = new List<BridgeEvent>();
        }

        private class Snapshot
        {
            [JsonProperty("players")] public List<BridgePlayer> Players = new List<BridgePlayer>();
        }

        private class BridgePlayer
        {
            [JsonProperty("ai_player_id")] public string AiPlayerId = "";
            [JsonProperty("server_id")] public string ServerId = "";
            [JsonProperty("status")] public string Status = "";
            [JsonProperty("declared_ai")] public bool DeclaredAi;
            [JsonProperty("activity")] public string Activity = "";
            [JsonProperty("base_position")] public List<float> BasePosition;
        }

        private class BridgeEvent
        {
            [JsonProperty("kind")] public string Kind = "";
            [JsonProperty("visibility")] public string Visibility = "";
            [JsonProperty("server_id")] public string ServerId = "";
            [JsonProperty("actor")] public string Actor = "";
            [JsonProperty("target")] public string Target = "";
            [JsonProperty("tick")] public int Tick;
            [JsonProperty("command_id")] public string CommandId = "";
            [JsonProperty("payload")] public Dictionary<string, object> Payload = new Dictionary<string, object>();
        }

        private class Avatar
        {
            public BaseEntity Entity;
            public Vector3 Target;
        }

        private class ActionReceipt
        {
            [JsonProperty("key")] public string Key = "";
            [JsonProperty("tick")] public int Tick;
            [JsonProperty("kind")] public string Kind = "";
            [JsonProperty("ai_id")] public string AiId = "";
            [JsonProperty("target")] public string Target = "";
            [JsonProperty("quantity")] public int Quantity;
            [JsonProperty("command_id")] public string CommandId = "";
            [JsonProperty("applied")] public bool Applied;
            [JsonProperty("reason")] public string Reason = "";
            [JsonProperty("recorded_utc")] public string RecordedUtc = "";
        }

        protected override void LoadDefaultConfig()
        {
            config = new Configuration();
            PrintWarning("Created the default KobaGenesisAgent configuration; Enabled is false.");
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
                PrintWarning($"Invalid KobaGenesisAgent configuration ({ex.Message}); using safe defaults.");
                config = new Configuration();
            }
            if (string.IsNullOrEmpty(config.SnapshotFile)) config.SnapshotFile = "KobaGenesis/adapter.json";
            if (string.IsNullOrEmpty(config.ServerId)) config.ServerId = "na-main";
            if (string.IsNullOrEmpty(config.Prefab)) config.Prefab = "assets/prefabs/npc/scientist/scientist.prefab";
            if (string.IsNullOrEmpty(config.ChatPrefix)) config.ChatPrefix = "[AI] ";
            if (config.MaxAvatars < 1) config.MaxAvatars = 1;
            if (config.SpawnRadius < 4f) config.SpawnRadius = 4f;
            if (config.MoveSpeed <= 0f) config.MoveSpeed = 1.5f;
            if (config.MaxActionDistance <= 0f) config.MaxActionDistance = 6f;
            if (string.IsNullOrEmpty(config.ExpansionPrefab)) config.ExpansionPrefab = "assets/prefabs/building core/foundation/foundation.prefab";
            if (config.AuthorizedBaseOwnerIds == null) config.AuthorizedBaseOwnerIds = new List<ulong>();
            if (string.IsNullOrEmpty(config.ActionReceiptFile)) config.ActionReceiptFile = "KobaGenesis/action-receipts.jsonl";
            SaveConfig();
        }

        private void OnServerInitialized()
        {
            LoadConfig();
            if (!config.Enabled)
            {
                Puts("KobaGenesisAgent loaded but disabled. Set Enabled=true and configure a spawn point before use.");
                return;
            }
            snapshotPath = Path.Combine(Interface.Oxide.DataDirectory, config.SnapshotFile);
            actionReceiptPath = Path.Combine(Interface.Oxide.DataDirectory, config.ActionReceiptFile);
            LoadActionReceipts();
            timer.Every(2f, ScanSnapshot);
            timer.Every(1f, MoveAvatars);
            Puts($"KobaGenesisAgent ready: watching {snapshotPath} for server {config.ServerId}.");
        }

        private void Unload()
        {
            foreach (var avatar in avatars.Values)
            {
                if (avatar?.Entity != null && !avatar.Entity.IsDestroyed) avatar.Entity.Kill();
            }
            avatars.Clear();
            bridgePlayers.Clear();
            executedActions.Clear();
        }

        private void ScanSnapshot()
        {
            if (!File.Exists(snapshotPath)) return;
            var write = File.GetLastWriteTimeUtc(snapshotPath);
            if (write <= lastWriteUtc) return;
            SnapshotEnvelope envelope;
            try
            {
                envelope = JsonConvert.DeserializeObject<SnapshotEnvelope>(File.ReadAllText(snapshotPath));
            }
            catch (Exception ex)
            {
                lastWriteUtc = write;
                PrintWarning($"KobaGenesisAgent could not parse snapshot: {ex.Message}");
                return;
            }
            if (envelope == null || envelope.SchemaVersion != 1 || envelope.Snapshot == null)
            {
                lastWriteUtc = write;
                return;
            }
            lastWriteUtc = write;
            Reconcile(envelope.Snapshot.Players);
            HandleEvents(envelope.Events);
        }

        private void Reconcile(List<BridgePlayer> players)
        {
            bridgePlayers.Clear();
            var keep = new HashSet<string>();
            foreach (var player in players ?? new List<BridgePlayer>())
            {
                if (player == null
                    || !player.DeclaredAi
                    || !string.Equals(player.Status, "online", StringComparison.Ordinal)
                    || !string.Equals(player.ServerId, config.ServerId, StringComparison.Ordinal)
                    || string.IsNullOrEmpty(player.AiPlayerId))
                {
                    continue;
                }
                bridgePlayers[player.AiPlayerId] = player;
                if (keep.Count >= config.MaxAvatars) break;
                keep.Add(player.AiPlayerId);
                if (avatars.ContainsKey(player.AiPlayerId)) continue;
                var entity = GameManager.server.CreateEntity(config.Prefab, RandomPoint(), Quaternion.identity);
                if (entity == null)
                {
                    PrintWarning($"KobaGenesisAgent could not create avatar prefab {config.Prefab}.");
                    continue;
                }
                entity.Spawn();
                entity.enableSaving = false;
                avatars[player.AiPlayerId] = new Avatar { Entity = entity, Target = RandomPoint() };
                if (config.Verbose) Puts($"[KOBA AI] spawned {player.AiPlayerId} ({player.Activity}).");
            }
            foreach (var id in avatars.Keys.ToList())
            {
                if (keep.Contains(id)) continue;
                var avatar = avatars[id];
                if (avatar?.Entity != null && !avatar.Entity.IsDestroyed) avatar.Entity.Kill();
                avatars.Remove(id);
            }
        }

        private Vector3 RandomPoint()
        {
            var angle = random.NextDouble() * Math.PI * 2.0;
            var distance = 4.0 + random.NextDouble() * Math.Max(4.0, config.SpawnRadius - 4.0);
            return new Vector3(
                config.SpawnX + (float)Math.Cos(angle) * (float)distance,
                config.SpawnY,
                config.SpawnZ + (float)Math.Sin(angle) * (float)distance
            );
        }

        private void MoveAvatars()
        {
            foreach (var avatar in avatars.Values)
            {
                var entity = avatar?.Entity;
                if (entity == null || entity.IsDestroyed) continue;
                var position = entity.transform.position;
                var offset = avatar.Target - position;
                if (offset.sqrMagnitude < 0.25f)
                {
                    avatar.Target = RandomPoint();
                    continue;
                }
                entity.transform.position = position + offset.normalized * config.MoveSpeed;
            }
        }

        private static string PayloadString(Dictionary<string, object> payload, params string[] keys)
        {
            if (payload == null) return string.Empty;
            foreach (var key in keys)
            {
                object value;
                if (!payload.TryGetValue(key, out value) || value == null) continue;
                var text = Convert.ToString(value);
                if (!string.IsNullOrEmpty(text)) return text;
            }
            return string.Empty;
        }

        private static int PayloadInt(Dictionary<string, object> payload, int fallback, params string[] keys)
        {
            int value;
            return int.TryParse(PayloadString(payload, keys), out value) ? value : fallback;
        }

        private static string ActionCommandId(BridgeEvent item)
        {
            if (item == null) return string.Empty;
            if (!string.IsNullOrEmpty(item.CommandId)) return item.CommandId;
            return PayloadString(item.Payload, "command_id");
        }

        private static string ActionKey(BridgeEvent item, string aiId, string target)
        {
            var commandId = ActionCommandId(item);
            if (!string.IsNullOrEmpty(commandId)) return commandId;
            var legacyQuantity = PayloadString(item.Payload, "quantity");
            return item.Tick + "|" + item.Kind + "|" + aiId + "|" + target + "|" + legacyQuantity;
        }

        private Vector3 ActionPosition(Avatar avatar, BridgePlayer player)
        {
            if (player != null && player.BasePosition != null && player.BasePosition.Count >= 3)
            {
                return new Vector3(player.BasePosition[0], player.BasePosition[1], player.BasePosition[2]);
            }
            if (avatar != null && avatar.Entity != null) return avatar.Entity.transform.position;
            return new Vector3(config.SpawnX, config.SpawnY, config.SpawnZ);
        }

        private static BuildingGrade.Enum GradeFor(string target)
        {
            var piece = (target ?? string.Empty).ToLowerInvariant();
            if (piece.Contains(".door.")) return BuildingGrade.Enum.None;
            if (piece.EndsWith(".twig")) return BuildingGrade.Enum.Twigs;
            if (piece.EndsWith(".wood")) return BuildingGrade.Enum.Wood;
            if (piece.EndsWith(".stone")) return BuildingGrade.Enum.Stone;
            if (piece.EndsWith(".metal")) return BuildingGrade.Enum.Metal;
            if (piece.EndsWith(".armored")) return BuildingGrade.Enum.TopTier;
            return BuildingGrade.Enum.None;
        }

        private bool IsAuthorizedOwner(BaseEntity entity)
        {
            if (entity == null) return false;
            if (config.ExecutorOwnerId != 0 && entity.OwnerID == config.ExecutorOwnerId) return true;
            if (config.AuthorizedBaseOwnerIds != null
                && config.AuthorizedBaseOwnerIds.Contains(entity.OwnerID)) return true;
            return config.AllowUnownedStructures && entity.OwnerID == 0;
        }

        private BuildingBlock NearbyBuilding(Vector3 position)
        {
            return BaseNetworkable.serverEntities
                .OfType<BuildingBlock>()
                .Where(candidate => candidate != null && !candidate.IsDestroyed
                    && Vector3.Distance(candidate.transform.position, position) <= config.MaxActionDistance)
                .OrderBy(candidate => Vector3.Distance(candidate.transform.position, position))
                .FirstOrDefault();
        }

        private void LoadActionReceipts()
        {
            if (string.IsNullOrEmpty(actionReceiptPath) || !File.Exists(actionReceiptPath)) return;
            string[] lines;
            try
            {
                lines = File.ReadAllLines(actionReceiptPath);
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent could not read action receipts: {ex.Message}");
                return;
            }
            foreach (var line in lines)
            {
                if (string.IsNullOrWhiteSpace(line)) continue;
                try
                {
                    var receipt = JsonConvert.DeserializeObject<ActionReceipt>(line);
                    if (receipt != null && receipt.Applied && !string.IsNullOrEmpty(receipt.Key))
                    {
                        executedActions.Add(receipt.Key);
                    }
                }
                catch (Exception ex)
                {
                    PrintWarning($"KobaGenesisAgent ignored an action receipt: {ex.Message}");
                }
            }
        }

        private void RecordAction(BridgeEvent item, string aiId, string target, int quantity, bool applied, string reason)
        {
            if (string.IsNullOrEmpty(actionReceiptPath)) return;
            var receipt = new ActionReceipt
            {
                Key = ActionKey(item, aiId, target),
                Tick = item.Tick,
                Kind = item.Kind ?? "",
                AiId = aiId,
                Target = target ?? "",
                Quantity = quantity,
                CommandId = ActionCommandId(item),
                Applied = applied,
                Reason = reason ?? "",
                RecordedUtc = DateTime.UtcNow.ToString("o"),
            };
            try
            {
                var directory = Path.GetDirectoryName(actionReceiptPath);
                if (!string.IsNullOrEmpty(directory)) Directory.CreateDirectory(directory);
                File.AppendAllText(actionReceiptPath, JsonConvert.SerializeObject(receipt) + Environment.NewLine);
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent could not persist an action receipt: {ex.Message}");
            }
        }

        private bool ApplyBaseUpgrade(Avatar avatar, BridgePlayer player, BridgeEvent item)
        {
            var grade = GradeFor(PayloadString(item.Payload, "target", "target_piece"));
            if (grade == BuildingGrade.Enum.None) return false;
            var position = ActionPosition(avatar, player);
            var block = NearbyBuilding(position);
            if (block == null || !IsAuthorizedOwner(block)) return false;
            block.UpgradeToGrade(grade);
            return true;
        }

        private bool ApplyExpansion(Avatar avatar, BridgePlayer player, BridgeEvent item)
        {
            if (string.IsNullOrEmpty(config.ExpansionPrefab)) return false;
            var position = ActionPosition(avatar, player);
            var anchor = NearbyBuilding(position);
            if (anchor != null && !IsAuthorizedOwner(anchor)) return false;
            if (anchor == null && !config.AllowUnownedStructures) return false;
            var entity = GameManager.server.CreateEntity(
                config.ExpansionPrefab,
                position,
                Quaternion.identity
            );
            if (entity == null) return false;
            entity.Spawn();
            entity.enableSaving = false;
            return true;
        }

        private bool ApplyCraft(Avatar avatar, BridgePlayer player, BridgeEvent item)
        {
            var shortname = PayloadString(item.Payload, "item_shortname", "item");
            var quantity = PayloadInt(item.Payload, 1, "quantity");
            if (string.IsNullOrEmpty(shortname) || quantity < 1) return false;
            var crafted = ItemManager.CreateByName(shortname, quantity);
            if (crafted == null) return false;
            var position = ActionPosition(avatar, player);
            var container = BaseNetworkable.serverEntities
                .OfType<StorageContainer>()
                .Where(candidate => candidate != null && !candidate.IsDestroyed
                    && Vector3.Distance(candidate.transform.position, position) <= config.MaxActionDistance
                    && IsAuthorizedOwner(candidate))
                .OrderBy(candidate => Vector3.Distance(candidate.transform.position, position))
                .FirstOrDefault();
            if (container != null)
            {
                if (container.inventory.Insert(crafted)) return true;
            }
            crafted.Drop(position + Vector3.up, Vector3.zero);
            return true;
        }

        private void HandleEvents(List<BridgeEvent> events)
        {
            PublishChat(events);
            ExecuteAdaptiveActions(events);
        }

        private void ExecuteAdaptiveActions(List<BridgeEvent> events)
        {
            if (!config.ExecuteAdaptiveActions) return;
            foreach (var item in events ?? new List<BridgeEvent>())
            {
                if (item == null || item.Visibility != "public") continue;
                if (item.Kind != "base_upgrade_chosen"
                    && item.Kind != "base_expansion_chosen"
                    && item.Kind != "craft_decided"
                    && item.Kind != "gear_crafted") continue;
                if (!string.IsNullOrEmpty(item.ServerId) && item.ServerId != config.ServerId) continue;
                var aiId = PayloadString(item.Payload, "ai_id");
                if (string.IsNullOrEmpty(aiId)) aiId = item.Actor;
                if (string.IsNullOrEmpty(aiId)) continue;
                Avatar avatar;
                if (!avatars.TryGetValue(aiId, out avatar) || avatar == null || avatar.Entity == null || avatar.Entity.IsDestroyed)
                {
                    if (config.Verbose) PrintWarning($"[KOBA AI] action skipped: no avatar for {aiId}");
                    continue;
                }
                var target = PayloadString(item.Payload, "target", "target_piece", "item_shortname", "item");
                var quantity = PayloadInt(item.Payload, 1, "quantity");
                var key = ActionKey(item, aiId, target);
                if (executedActions.Contains(key)) continue;
                BridgePlayer player;
                bridgePlayers.TryGetValue(aiId, out player);
                bool applied;
                if (item.Kind == "base_upgrade_chosen")
                {
                    applied = ApplyBaseUpgrade(avatar, player, item);
                }
                else if (item.Kind == "base_expansion_chosen")
                {
                    applied = ApplyExpansion(avatar, player, item);
                }
                else
                {
                    applied = ApplyCraft(avatar, player, item);
                }
                if (!applied)
                {
                    PrintWarning($"[KOBA AI] executor rejected {item.Kind} for {aiId} target {target}");
                    RecordAction(item, aiId, target, quantity, false, "rejected");
                }
                else
                {
                    executedActions.Add(key);
                    RecordAction(item, aiId, target, quantity, true, "applied");
                    if (config.Verbose) Puts($"[KOBA AI] executor applied {item.Kind} for {aiId} target {target}");
                }
            }
        }

        private void PublishChat(List<BridgeEvent> events)
        {
            foreach (var item in events ?? new List<BridgeEvent>())
            {
                if (item == null || item.Kind != "chat" || item.Visibility != "public") continue;
                if (!string.IsNullOrEmpty(item.ServerId) && item.ServerId != config.ServerId) continue;
                if (item.Payload == null || !item.Payload.TryGetValue("message", out var message)) continue;
                var text = Convert.ToString(message);
                if (string.IsNullOrEmpty(text)) continue;
                var prefix = config.ShowAiTag ? config.ChatPrefix : string.Empty;
                Server.Broadcast(prefix + text);
                if (config.Verbose) Puts($"[KOBA AI] chat: {text}");
            }
        }
    }
}
