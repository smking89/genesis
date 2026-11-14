// Reference: System.Net.Http
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using Newtonsoft.Json;
using Oxide.Core;
using Oxide.Plugins;
using Rust;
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
        private readonly HashSet<string> seenNonces = new HashSet<string>();
        private readonly System.Random random = new System.Random(7331);
        private readonly Dictionary<ulong, Dictionary<string, float>> fightDamage = new Dictionary<ulong, Dictionary<string, float>>();
        private static readonly int LineOfSightMask = BuildLineOfSightMask();
        private bool unloading;
        private static readonly HttpClient ackClient = new HttpClient();

        private class Configuration
        {
            [JsonProperty("Enabled")] public bool Enabled = false;
            [JsonProperty("Snapshot file")] public string SnapshotFile = "KobaGenesis/adapter.json";
            [JsonProperty("Server id")] public string ServerId = "na-main";
            [JsonProperty("Avatar prefab")] public string Prefab = "assets/rust.ai/agents/npcplayer/humannpc/scientist/scientistnpc_full_any.prefab";
            [JsonProperty("Spawn x")] public float SpawnX = 0f;
            [JsonProperty("Spawn y")] public float SpawnY = 1f;
            [JsonProperty("Spawn z")] public float SpawnZ = 0f;
            [JsonProperty("Spawn radius")] public float SpawnRadius = 40f;
            [JsonProperty("Spawn on beach")] public bool SpawnOnBeach = true;
            [JsonProperty("Starter items", ObjectCreationHandling = ObjectCreationHandling.Replace)] public List<string> StarterItems = new List<string> { "rock", "torch" };
            [JsonProperty("Starter ammo", ObjectCreationHandling = ObjectCreationHandling.Replace)] public Dictionary<string, int> StarterAmmo = new Dictionary<string, int> { ["ammo.rifle"] = 60 };
            [JsonProperty("Respawn seconds")] public float RespawnSeconds = 5f;
            [JsonProperty("Combat enabled")] public bool CombatEnabled = true;
            [JsonProperty("Combat range")] public float CombatRange = 3f;
            [JsonProperty("Aggro range")] public float AggroRange = 12f;
            [JsonProperty("Combat damage")] public float CombatDamage = 12f;
            [JsonProperty("Combat interval seconds")] public float CombatIntervalSeconds = 1.5f;
            [JsonProperty("Require line of sight")] public bool RequireLineOfSight = true;
            [JsonProperty("Line of sight cache seconds")] public float LosCacheSeconds = 0.75f;
            [JsonProperty("Guard safezones")] public bool GuardSafezones = true;
            [JsonProperty("Guard monument zones")] public bool GuardMonumentZones = true;
            [JsonProperty("Use navmesh")] public bool UseNavmesh = true;
            [JsonProperty("Navmesh speed fraction")] public float NavmeshSpeedFraction = 1f;
            [JsonProperty("Raid window")] public string RaidWindow = "";
            [JsonProperty("PvE only")] public bool PveOnly = false;
            [JsonProperty("Respect building privilege")] public bool RespectBuildingPrivilege = true;
            [JsonProperty("Block no-respawn zones")] public bool BlockNoRespawnZones = true;
            [JsonProperty("Spawn protection seconds")] public float SpawnProtectionSeconds = 10f;
            [JsonProperty("Retreat distance")] public float RetreatDistance = 2f;
            [JsonProperty("Peek distance")] public float PeekDistance = 2f;
            [JsonProperty("Aggro memory seconds")] public float AggroMemorySeconds = 8f;
            [JsonProperty("Leash range")] public float LeashRange = 35f;
            [JsonProperty("Respect teams")] public bool RespectTeams = true;
            [JsonProperty("Report combat telemetry")] public bool ReportCombatTelemetry = true;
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
            [JsonProperty("Action receipt max bytes")] public long ActionReceiptMaxBytes = 1048576;
            [JsonProperty("Action acknowledgement URL")] public string ActionAckUrl = "";
            [JsonProperty("Action acknowledgement token")] public string ActionAckToken = "";
            [JsonProperty("Action acknowledgement timeout seconds")] public int ActionAckTimeoutSeconds = 4;
            [JsonProperty("Report AI deaths")] public bool ReportAiDeaths = true;
            [JsonProperty("Genesis event URL")] public string GenesisEventUrl = "";
            [JsonProperty("Genesis event token")] public string GenesisEventToken = "";
            [JsonProperty("Require signed commands")] public bool RequireSignedCommands = false;
            [JsonProperty("Command signing secret")] public string CommandSigningSecret = "";
            [JsonProperty("Command max age seconds")] public int CommandMaxAgeSeconds = 60;
            [JsonProperty("Allowed action targets")] public List<string> AllowedActionTargets = new List<string> { "base.core.", "base.door.", "base.expansion." };
            [JsonProperty("Authorized team ids")] public List<ulong> AuthorizedTeamIds = new List<ulong>();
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
            [JsonProperty("base_owner_id")] public ulong BaseOwnerId;
            [JsonProperty("base_team_id")] public ulong BaseTeamId;
            [JsonProperty("base_authorized_user_ids")] public List<ulong> BaseAuthorizedUserIds = new List<ulong>();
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
            [JsonProperty("auth")] public CommandAuth Auth;
            [JsonProperty("payload")] public Dictionary<string, object> Payload = new Dictionary<string, object>();
        }

        private class CommandAuth
        {
            [JsonProperty("version")] public int Version;
            [JsonProperty("issued_at")] public long IssuedAt;
            [JsonProperty("expires_at")] public long ExpiresAt;
            [JsonProperty("nonce")] public string Nonce = "";
            [JsonProperty("signature")] public string Signature = "";
        }

        private class Avatar
        {
            public BaseEntity Entity;
            public Vector3 Target;
            public Vector3 Home;
            public DateTime RespawnAtUtc = DateTime.MinValue;
            public DateTime NextAttackUtc = DateTime.MinValue;
            public DateTime SpawnedAtUtc = DateTime.UtcNow;
            public DateTime AggroUntilUtc = DateTime.MinValue;
            public DateTime CombatStartedUtc = DateTime.MinValue;
            public DateTime LastCombatUtc = DateTime.MinValue;
            public DateTime NextTelemetryUtc = DateTime.MinValue;
            public DateTime NextIncomingTelemetryUtc = DateTime.MinValue;
            public DateTime NextVisibilityCheckUtc = DateTime.MinValue;
            public ulong AggroTargetId;
            public ulong VisibilityTargetId;
            public ulong TeamId;
            public Vector3 LastKnownTargetPosition;
            public bool LastVisibility;
            public int PeekSign = 1;
            public float DamageDealt;
            public string LastWeapon = "";
            public bool InCombat;
            public bool DeathReported;
            public bool SuppressDeathReport;
        }

        public class ActionReceipt
        {
            [JsonProperty("key")] public string Key = "";
            [JsonProperty("tick")] public int Tick;
            [JsonProperty("kind")] public string Kind = "";
            [JsonProperty("ai_id")] public string AiId = "";
            [JsonProperty("target")] public string Target = "";
            [JsonProperty("quantity")] public int Quantity;
            [JsonProperty("command_id")] public string CommandId = "";
            [JsonProperty("nonce")] public string Nonce = "";
            [JsonProperty("applied")] public bool Applied;
            [JsonProperty("reason")] public string Reason = "";
            [JsonProperty("base_tier")] public string BaseTier = "";
            [JsonProperty("crafted_items")] public Dictionary<string, int> CraftedItems = new Dictionary<string, int>();
            [JsonProperty("placement")] public string Placement = "";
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
            if (string.IsNullOrEmpty(config.Prefab)) config.Prefab = "assets/rust.ai/agents/npcplayer/humannpc/scientist/scientistnpc_full_any.prefab";
            if (string.IsNullOrEmpty(config.ChatPrefix)) config.ChatPrefix = "[AI] ";
            if (config.MaxAvatars < 1) config.MaxAvatars = 1;
            if (config.SpawnRadius < 4f) config.SpawnRadius = 4f;
            if (config.StarterItems == null) config.StarterItems = new List<string> { "rock", "torch" };
            if (config.StarterAmmo == null) config.StarterAmmo = new Dictionary<string, int>();
            if (config.RespawnSeconds < 0f) config.RespawnSeconds = 0f;
            if (config.CombatRange < 1f) config.CombatRange = 1f;
            if (config.AggroRange < config.CombatRange) config.AggroRange = config.CombatRange;
            if (config.CombatDamage <= 0f) config.CombatDamage = 12f;
            if (config.CombatIntervalSeconds < 0.25f) config.CombatIntervalSeconds = 0.25f;
            if (config.LosCacheSeconds < 0.1f) config.LosCacheSeconds = 0.1f;
            if (config.LosCacheSeconds > 5f) config.LosCacheSeconds = 5f;
            if (config.RetreatDistance < 0f) config.RetreatDistance = 0f;
            if (config.PeekDistance < 0f) config.PeekDistance = 0f;
            if (config.AggroMemorySeconds < 0f) config.AggroMemorySeconds = 0f;
            if (config.LeashRange < config.AggroRange) config.LeashRange = config.AggroRange;
            if (config.NavmeshSpeedFraction <= 0f) config.NavmeshSpeedFraction = 1f;
            if (config.NavmeshSpeedFraction > 1f) config.NavmeshSpeedFraction = 1f;
            if (config.SpawnProtectionSeconds < 0f) config.SpawnProtectionSeconds = 0f;
            if (config.MoveSpeed <= 0f) config.MoveSpeed = 1.5f;
            if (config.MaxActionDistance <= 0f) config.MaxActionDistance = 6f;
            if (string.IsNullOrEmpty(config.ExpansionPrefab)) config.ExpansionPrefab = "assets/prefabs/building core/foundation/foundation.prefab";
            if (config.AuthorizedBaseOwnerIds == null) config.AuthorizedBaseOwnerIds = new List<ulong>();
            if (string.IsNullOrEmpty(config.ActionReceiptFile)) config.ActionReceiptFile = "KobaGenesis/action-receipts.jsonl";
            if (config.ActionReceiptMaxBytes < 4096) config.ActionReceiptMaxBytes = 4096;
            if (config.ActionAckTimeoutSeconds < 1) config.ActionAckTimeoutSeconds = 4;
            if (string.IsNullOrEmpty(config.GenesisEventUrl) && !string.IsNullOrEmpty(config.ActionAckUrl))
            {
                const string ackSuffix = "/v1/action/ack";
                if (config.ActionAckUrl.EndsWith(ackSuffix, StringComparison.OrdinalIgnoreCase))
                {
                    config.GenesisEventUrl = config.ActionAckUrl.Substring(0, config.ActionAckUrl.Length - ackSuffix.Length) + "/v1/event";
                }
            }
            if (string.IsNullOrEmpty(config.GenesisEventToken)) config.GenesisEventToken = config.ActionAckToken;
            if (config.CommandMaxAgeSeconds < 1) config.CommandMaxAgeSeconds = 60;
            if (config.AllowedActionTargets == null) config.AllowedActionTargets = new List<string>();
            if (config.AuthorizedTeamIds == null) config.AuthorizedTeamIds = new List<ulong>();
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
            timer.Every(1f, RespawnAvatars);
            timer.Every(1f, CombatAvatars);
            Puts($"KobaGenesisAgent ready: watching {snapshotPath} for server {config.ServerId}.");
        }

        private void Unload()
        {
            unloading = true;
            foreach (var avatar in avatars.Values)
            {
                if (avatar != null) avatar.SuppressDeathReport = true;
                if (avatar?.Entity != null && !avatar.Entity.IsDestroyed) avatar.Entity.Kill();
            }
            avatars.Clear();
            bridgePlayers.Clear();
            executedActions.Clear();
            seenNonces.Clear();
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
                if (avatars.TryGetValue(player.AiPlayerId, out var existing))
                {
                    if (NeedsRespawn(existing)) ScheduleRespawn(existing, player.AiPlayerId);
                    continue;
                }
                var avatar = SpawnAvatar(player);
                if (avatar == null) continue;
                avatars[player.AiPlayerId] = avatar;
                if (config.Verbose) Puts($"[KOBA AI] spawned {player.AiPlayerId} ({player.Activity}).");
            }
            foreach (var id in avatars.Keys.ToList())
            {
                if (keep.Contains(id)) continue;
                var avatar = avatars[id];
                if (avatar != null) avatar.SuppressDeathReport = true;
                if (avatar?.Entity != null && !avatar.Entity.IsDestroyed) avatar.Entity.Kill();
                avatars.Remove(id);
            }
        }

        private Avatar SpawnAvatar(BridgePlayer player)
        {
            var entity = CreateAvatar(player);
            if (entity == null) return null;
            var home = entity.transform.position;
            return new Avatar { Entity = entity, Target = home, Home = home, SpawnedAtUtc = DateTime.UtcNow, TeamId = player?.BaseTeamId ?? 0 };
        }

        private static bool NeedsRespawn(Avatar avatar)
        {
            var entity = avatar?.Entity;
            if (entity == null || entity.IsDestroyed) return true;
            var player = entity as BasePlayer;
            return player != null && player.IsDead();
        }

        private void ScheduleRespawn(Avatar avatar, string aiPlayerId)
        {
            if (avatar == null || avatar.RespawnAtUtc != DateTime.MinValue) return;
            avatar.RespawnAtUtc = DateTime.UtcNow.AddSeconds(config.RespawnSeconds);
            if (config.Verbose) Puts($"[KOBA AI] {aiPlayerId} died; respawning in {config.RespawnSeconds:0.#}s.");
        }

        private void RespawnAvatars()
        {
            foreach (var id in avatars.Keys.ToList())
            {
                var avatar = avatars[id];
                if (!NeedsRespawn(avatar)) continue;
                if (avatar.RespawnAtUtc == DateTime.MinValue)
                {
                    ScheduleRespawn(avatar, id);
                    if (!avatar.DeathReported)
                    {
                        avatar.DeathReported = true;
                        SendAiDeath(id, avatar, null);
                    }
                }
                if (DateTime.UtcNow < avatar.RespawnAtUtc) continue;

                BridgePlayer player;
                if (!bridgePlayers.TryGetValue(id, out player)) continue;
                var replacement = SpawnAvatar(player);
                if (replacement == null)
                {
                    avatar.RespawnAtUtc = DateTime.UtcNow.AddSeconds(Math.Max(2f, config.RespawnSeconds));
                    continue;
                }
                avatars[id] = replacement;
                if (config.Verbose) Puts($"[KOBA AI] respawned {id} on the beach.");
            }
        }

        private void OnEntityDeath(BaseCombatEntity entity, HitInfo info)
        {
            if (unloading || entity == null) return;
            var player = entity as BasePlayer;
            if (player == null) return;
            if (!TryGetAvatar(player, out var aiId, out var avatar))
            {
                fightDamage.Remove(player.userID);
                return;
            }
            HandleAvatarDeath(aiId, avatar, info?.InitiatorPlayer, info);
        }

        private void HandleAvatarDeath(string aiId, Avatar avatar, BasePlayer killer, HitInfo info)
        {
            if (avatar == null || avatar.SuppressDeathReport) return;
            ScheduleRespawn(avatar, aiId);
            if (avatar.DeathReported) return;
            avatar.DeathReported = true;
            SendAiDeath(aiId, avatar, killer, info);
            ClearAggro(avatar);
        }

        private void CombatAvatars()
        {
            if (!config.CombatEnabled || config.PveOnly || unloading || !IsRaidWindowOpen()) return;
            var now = DateTime.UtcNow;
            var avatarEntities = new HashSet<BaseEntity>();
            foreach (var avatar in avatars.Values)
            {
                if (avatar?.Entity != null) avatarEntities.Add(avatar.Entity);
            }
            foreach (var pair in avatars)
            {
                var avatar = pair.Value;
                var attacker = avatar?.Entity as BasePlayer;
                if (attacker == null || attacker.IsDestroyed || attacker.IsDead()) continue;
                if (IsSpawnProtected(avatar)) continue;
                if (InGuardedZone(attacker)) continue;
                if (config.RespectBuildingPrivilege && attacker.IsBuildingBlocked()) continue;
                if (config.BlockNoRespawnZones && attacker.InNoRespawnZone()) continue;
                var target = FindCombatTarget(attacker, avatar, avatarEntities, now);
                if (target == null)
                {
                    if (avatar.InCombat)
                    {
                        ClearAggro(avatar);
                        avatar.Target = avatar.Home;
                    }
                    continue;
                }

                var distance = Vector3.Distance(attacker.transform.position, target.transform.position);
                var distanceFromHome = Vector3.Distance(attacker.transform.position, avatar.Home);
                if (distance > config.LeashRange || distanceFromHome > config.LeashRange)
                {
                    ClearAggro(avatar);
                    avatar.Target = avatar.Home;
                    continue;
                }

                avatar.InCombat = true;
                avatar.AggroTargetId = target.userID;
                avatar.AggroUntilUtc = now.AddSeconds(config.AggroMemorySeconds);
                avatar.LastKnownTargetPosition = target.transform.position;
                if (avatar.CombatStartedUtc == DateTime.MinValue) avatar.CombatStartedUtc = now;
                avatar.LastCombatUtc = now;
                avatar.Target = CombatMoveTarget(avatar, attacker, target, distance);

                if (distance > config.CombatRange || now < avatar.NextAttackUtc) continue;
                if (InGuardedZone(attacker) || InGuardedZone(target)) continue;
                if (config.RespectBuildingPrivilege && (attacker.IsBuildingBlocked() || target.IsBuildingBlocked())) continue;
                if (config.BlockNoRespawnZones && (attacker.InNoRespawnZone() || target.InNoRespawnZone())) continue;
                if (config.RequireLineOfSight && !HasCachedLineOfSight(avatar, attacker, target, now))
                {
                    if (distance <= config.CombatRange + config.PeekDistance) avatar.Target = PeekPoint(avatar, attacker, target);
                    continue;
                }

                avatar.NextAttackUtc = now.AddSeconds(config.CombatIntervalSeconds);
                var weapon = AttackWithWeapon(attacker, target);
                if (weapon == null)
                {
                    if (config.Verbose) PrintWarning($"[KOBA AI] {pair.Key} has no usable equipped weapon.");
                    continue;
                }
                avatar.LastWeapon = weapon;
                if (config.Verbose) Puts($"[KOBA AI] {pair.Key} hit {target.displayName} with {weapon}.");
                if (target.IsDead())
                {
                    ReportAiKill(pair.Key, target, weapon, avatar);
                    fightDamage.Remove(target.userID);
                    ClearAggro(avatar);
                }
            }
        }

        private BasePlayer FindCombatTarget(BasePlayer attacker, Avatar avatar, HashSet<BaseEntity> avatarEntities, DateTime now)
        {
            if (avatar != null && avatar.AggroTargetId != 0 && now < avatar.AggroUntilUtc)
            {
                var remembered = BasePlayer.FindByID(avatar.AggroTargetId);
                if (IsCombatCandidate(remembered, attacker, avatar, avatarEntities)
                    && Vector3.Distance(attacker.transform.position, remembered.transform.position) <= config.LeashRange)
                {
                    return remembered;
                }
            }
            BasePlayer best = null;
            var bestDistance = float.MaxValue;
            var players = BasePlayer.activePlayerList;
            if (players == null) return null;
            var position = attacker.transform.position;
            foreach (var candidate in players)
            {
                if (!IsCombatCandidate(candidate, attacker, avatar, avatarEntities)) continue;
                var distance = Vector3.Distance(position, candidate.transform.position);
                if (distance > config.AggroRange || distance >= bestDistance) continue;
                best = candidate;
                bestDistance = distance;
            }
            return best;
        }

        private bool IsCombatCandidate(BasePlayer candidate, BasePlayer attacker, Avatar avatar, HashSet<BaseEntity> avatarEntities)
        {
            if (candidate == null || candidate == attacker || candidate.IsNpc
                || candidate.IsDead() || !candidate.IsConnected
                || avatarEntities.Contains(candidate)) return false;
            if (candidate.userID == 0) return false;
            if (InGuardedZone(candidate)) return false;
            if (config.RespectBuildingPrivilege && candidate.IsBuildingBlocked()) return false;
            if (config.BlockNoRespawnZones && candidate.InNoRespawnZone()) return false;
            if (IsFriendly(attacker, avatar, candidate)) return false;
            return true;
        }

        private bool IsFriendly(BasePlayer attacker, Avatar avatar, BasePlayer candidate)
        {
            if (!config.RespectTeams || attacker == null || candidate == null) return false;
            if (avatar != null && avatar.TeamId != 0 && candidate.currentTeam == avatar.TeamId) return true;
            return attacker.currentTeam != 0 && attacker.currentTeam == candidate.currentTeam;
        }

        private Vector3 CombatMoveTarget(Avatar avatar, BasePlayer attacker, BasePlayer target, float distance)
        {
            var toTarget = target.transform.position - attacker.transform.position;
            if (distance < config.RetreatDistance && toTarget.sqrMagnitude > 0.01f)
            {
                return attacker.transform.position - toTarget.normalized * config.RetreatDistance;
            }
            return target.transform.position;
        }

        private Vector3 PeekPoint(Avatar avatar, BasePlayer attacker, BasePlayer target)
        {
            var toTarget = target.transform.position - attacker.transform.position;
            var direction = toTarget.sqrMagnitude > 0.01f ? toTarget.normalized : attacker.transform.forward;
            avatar.PeekSign = avatar.PeekSign == 1 ? -1 : 1;
            return attacker.transform.position
                + Vector3.Cross(Vector3.up, direction) * (avatar.PeekSign * Math.Max(0.5f, config.PeekDistance))
                + direction * 0.5f;
        }

        private bool HasCachedLineOfSight(Avatar avatar, BasePlayer attacker, BasePlayer target, DateTime now)
        {
            if (avatar == null) return HasLineOfSight(attacker, target);
            if (avatar.VisibilityTargetId == target.userID && now < avatar.NextVisibilityCheckUtc)
            {
                return avatar.LastVisibility;
            }
            avatar.VisibilityTargetId = target.userID;
            avatar.LastVisibility = HasLineOfSight(attacker, target);
            avatar.NextVisibilityCheckUtc = now.AddSeconds(config.LosCacheSeconds);
            return avatar.LastVisibility;
        }

        private static int BuildLineOfSightMask()
        {
            var mask = LayerMask.GetMask("Terrain", "World", "Construction", "Default", "Water");
            return mask == 0 ? -1 : mask;
        }

        private static bool HasLineOfSight(BasePlayer attacker, BasePlayer target)
        {
            if (attacker == null || target == null) return false;
            var origin = attacker.transform.position + Vector3.up * 1.6f;
            var destination = target.transform.position + Vector3.up * 1.2f;
            var delta = destination - origin;
            if (delta.sqrMagnitude < 0.0001f) return true;
            return attacker.IsVisible(new Ray(origin, delta.normalized), LineOfSightMask, delta.magnitude + 0.5f);
        }

        private void OnEntityTakeDamage(BaseCombatEntity entity, HitInfo info)
        {
            if (unloading || entity == null || info == null) return;
            var victim = entity as BasePlayer;
            if (victim == null) return;

            if (TryGetAvatar(victim, out var victimAiId, out var victimAvatar) && IsSpawnProtected(victimAvatar))
            {
                if (info.damageTypes != null) info.damageTypes.ScaleAll(0f);
                return;
            }

            var attacker = info.Initiator as BasePlayer ?? info.InitiatorPlayer;
            var damage = info.damageTypes != null ? info.damageTypes.Total() : 0f;
            if (attacker == null || damage <= 0f) return;
            var now = DateTime.UtcNow;

            if (victimAvatar != null)
            {
                // A human hitting a declared AI is combat telemetry too: it lets
                // GENESIS cancel that AI's queued chat before it is broadcast.
                if (!TryGetAvatar(attacker, out _, out _))
                {
                    ReportIncomingDamage(victimAiId, victimAvatar, attacker, damage, info, now);
                }
                return;
            }

            if (TryGetAvatar(attacker, out var aiId, out var avatar))
            {
                avatar.DamageDealt += damage;
                avatar.LastWeapon = WeaponName(info);
                avatar.LastCombatUtc = now;
                if (avatar.CombatStartedUtc == DateTime.MinValue) avatar.CombatStartedUtc = now;
                RecordFightDamage(victim.userID, "ai:" + aiId, damage);
                ReportCombatDamage(aiId, avatar, victim, damage, now);
                return;
            }

            RecordFightDamage(victim.userID, "human:" + attacker.userID, damage);
        }

        private bool TryGetAvatar(BasePlayer player, out string aiId, out Avatar avatar)
        {
            foreach (var pair in avatars)
            {
                if (!ReferenceEquals(pair.Value?.Entity, player)) continue;
                aiId = pair.Key;
                avatar = pair.Value;
                return true;
            }
            aiId = "";
            avatar = null;
            return false;
        }

        private void ClearAggro(Avatar avatar)
        {
            if (avatar == null) return;
            avatar.InCombat = false;
            avatar.AggroTargetId = 0;
            avatar.AggroUntilUtc = DateTime.MinValue;
            avatar.VisibilityTargetId = 0;
            avatar.NextVisibilityCheckUtc = DateTime.MinValue;
            avatar.LastVisibility = false;
            avatar.CombatStartedUtc = DateTime.MinValue;
            avatar.DamageDealt = 0f;
            avatar.LastWeapon = "";
        }

        private void RecordFightDamage(ulong victimId, string source, float damage)
        {
            if (victimId == 0 || string.IsNullOrEmpty(source) || damage <= 0f) return;
            Dictionary<string, float> contributions;
            if (!fightDamage.TryGetValue(victimId, out contributions))
            {
                contributions = new Dictionary<string, float>();
                fightDamage[victimId] = contributions;
            }
            float current;
            contributions.TryGetValue(source, out current);
            contributions[source] = current + damage;
        }

        private List<string> AssistIds(ulong victimId, string killerKey)
        {
            var assists = new List<string>();
            Dictionary<string, float> contributions;
            if (!fightDamage.TryGetValue(victimId, out contributions)) return assists;
            foreach (var pair in contributions)
            {
                if (pair.Key != killerKey && pair.Value > 0f) assists.Add(pair.Key);
            }
            return assists;
        }

        private void ReportCombatDamage(string aiId, Avatar avatar, BasePlayer victim, float damage, DateTime now)
        {
            if (!config.ReportCombatTelemetry || avatar == null || victim == null || now < avatar.NextTelemetryUtc) return;
            avatar.NextTelemetryUtc = now.AddSeconds(1f);
            var payload = new Dictionary<string, object>
            {
                ["ai_id"] = aiId,
                ["victim_id"] = victim.userID,
                ["victim_name"] = victim.displayName ?? "",
                ["weapon"] = avatar.LastWeapon ?? "",
                ["damage"] = damage,
                ["total_damage"] = avatar.DamageDealt,
                ["fight_duration_seconds"] = FightSeconds(avatar),
            };
            QueueGenesisEvent("ai_damaged_human", aiId, "human:" + victim.userID, payload);
        }

        private void ReportIncomingDamage(
            string aiId,
            Avatar avatar,
            BasePlayer attacker,
            float damage,
            HitInfo info,
            DateTime now)
        {
            if (!config.ReportCombatTelemetry || avatar == null || attacker == null || now < avatar.NextIncomingTelemetryUtc) return;
            avatar.NextIncomingTelemetryUtc = now.AddSeconds(1f);
            var position = avatar.Entity != null ? avatar.Entity.transform.position : Vector3.zero;
            var payload = new Dictionary<string, object>
            {
                ["ai_id"] = aiId,
                ["attacker_id"] = attacker.userID,
                ["attacker_name"] = attacker.displayName ?? "",
                ["weapon"] = WeaponName(info),
                ["damage"] = damage,
                ["position"] = new[] { position.x, position.y, position.z },
            };
            QueueGenesisEvent("ai_damage_received", aiId, "human:" + attacker.userID, payload);
        }

        private static string WeaponName(HitInfo info)
        {
            if (info == null) return "";
            var weapon = info.WeaponPrefab ?? info.Weapon;
            return weapon != null ? weapon.ShortPrefabName ?? "" : "";
        }

        private static double FightSeconds(Avatar avatar)
        {
            if (avatar == null || avatar.CombatStartedUtc == DateTime.MinValue) return 0d;
            return Math.Max(0d, (DateTime.UtcNow - avatar.CombatStartedUtc).TotalSeconds);
        }

        private static int LootCount(BasePlayer player)
        {
            var inventory = player?.inventory;
            if (inventory == null) return 0;
            return (inventory.containerBelt?.itemList?.Count ?? 0) + (inventory.containerMain?.itemList?.Count ?? 0);
        }

        private bool IsSpawnProtected(Avatar avatar)
        {
            if (avatar == null) return false;
            var seconds = avatar.SpawnedAtUtc == DateTime.MinValue
                ? 0f
                : (float)(DateTime.UtcNow - avatar.SpawnedAtUtc).TotalSeconds;
            return seconds >= 0f && seconds < config.SpawnProtectionSeconds;
        }

        private bool IsRaidWindowOpen()
        {
            if (string.IsNullOrWhiteSpace(config.RaidWindow)) return true;
            var parts = config.RaidWindow.Split('-');
            if (parts.Length != 2) return true;
            TimeSpan start;
            TimeSpan end;
            if (!TimeSpan.TryParse(parts[0].Trim(), out start) || !TimeSpan.TryParse(parts[1].Trim(), out end)) return true;
            var now = DateTime.UtcNow.TimeOfDay;
            return start <= end
                ? now >= start && now <= end
                : now >= start || now <= end;
        }

        private bool InGuardedZone(BasePlayer player)
        {
            if (player == null) return false;
            if (config.GuardSafezones && player.InSafeZone()) return true;
            if (!config.GuardMonumentZones) return false;

            List<MonumentInfo> monuments = TerrainMeta.Path?.Monuments;
            if (monuments != null)
            {
                var position = player.transform.position;
                foreach (var monument in monuments)
                {
                    if (monument != null && monument.IsSafeZone && monument.IsInBounds(position)) return true;
                }
            }

            // Check the whole avatar OBB, not only its center, so edge overlap is not a free hit.
            return TriggerSafeZone.allSafeZones != null
                && TriggerSafeZone.allSafeZones.Count > 0
                && TriggerSafeZone.IsBoundsInsideSafeZone(player.WorldSpaceBounds(), true);
        }

        private string AttackWithWeapon(BasePlayer attacker, BasePlayer target)
        {
            var item = attacker.GetActiveItem();
            if (item == null && attacker.inventory?.containerBelt != null)
            {
                item = attacker.inventory.containerBelt.GetSlot(0);
                if (item != null) attacker.UpdateActiveItem(item.uid);
            }
            var held = item?.GetHeldEntity() as HeldEntity;
            if (held == null) return null;

            var name = held.ShortPrefabName;
            if (string.IsNullOrEmpty(name)) name = held.GetType().Name;

            var melee = held as BaseMelee;
            if (melee != null)
            {
                var hit = BuildMeleeHit(attacker, target, held);
                melee.GetAttackStats(hit);
                melee.DoAttackShared(hit);
                return name;
            }

            var projectile = held as BaseProjectile;
            if (projectile != null && projectile.CanAiAttack())
            {
                AimAt(attacker, target);
                if (projectile.primaryMagazine != null && projectile.primaryMagazine.contents <= 0)
                {
                    ReloadFromReserve(attacker, projectile);
                }
                projectile.ServerUse(HeldEntityServerUseParams.Default);
                return name;
            }
            return null;
        }

        private void ReloadFromReserve(BasePlayer attacker, BaseProjectile projectile)
        {
            var magazine = projectile?.primaryMagazine;
            if (magazine == null) return;
            if (attacker?.inventory == null) return;
            var ammoType = magazine.ammoType;
            if (ammoType == null)
            {
                projectile.ServerReload();
                return;
            }

            var free = magazine.capacity - magazine.contents;
            var requested = Math.Min(free, attacker.inventory.GetAmount(ammoType.itemid));
            if (requested <= 0) return;

            var before = magazine.contents;
            projectile.ServerReload();
            // NPC reloads can fill the magazine without removing reserve ammo; reconcile the
            // requested rounds so configured ammo is finite. If fewer than a full magazine
            // remain, load only that partial reserve instead of creating phantom rounds.
            var taken = attacker.inventory.Take(null, ammoType.itemid, requested);
            if (taken > 0) magazine.contents = Math.Min(magazine.capacity, before + taken);
        }

        private static HitInfo BuildMeleeHit(BasePlayer attacker, BasePlayer target, HeldEntity held)
        {
            var origin = attacker.eyes.position;
            var destination = target.transform.position + Vector3.up * 1.2f;
            return new HitInfo
            {
                Initiator = attacker,
                WeaponPrefab = held,
                Weapon = held as AttackEntity,
                HitEntity = target,
                HitPositionWorld = destination,
                HitNormalWorld = Vector3.up,
                PointStart = origin,
                PointEnd = destination,
                DoHitEffects = true,
                DoDecals = true,
                UseProtection = true,
                UseProtectionForNPCs = true,
                DidHit = true,
                damageTypes = new DamageTypeList(),
            };
        }

        private static void AimAt(BasePlayer attacker, BasePlayer target)
        {
            var destination = target.transform.position + Vector3.up * 1.2f;
            attacker.eyes.rotation = Quaternion.LookRotation(destination - attacker.eyes.position);
        }

        private void ReportAiKill(string aiId, BasePlayer victim, string weapon, Avatar avatar)
        {
            if (victim == null || !config.ReportAiDeaths) return;
            ulong victimId = victim.userID;
            var payload = new Dictionary<string, object>
            {
                ["ai_id"] = aiId,
                ["victim_id"] = victimId,
                ["victim_name"] = victim.displayName ?? "",
                ["weapon"] = weapon ?? "",
                ["damage"] = avatar != null && avatar.DamageDealt > 0f ? avatar.DamageDealt : config.CombatDamage,
                ["assists"] = AssistIds(victimId, "ai:" + aiId),
                ["loot_items"] = LootCount(victim),
                ["loot_loss"] = LootCount(victim),
                ["fight_duration_seconds"] = FightSeconds(avatar),
            };
            QueueGenesisEvent("ai_killed_human", aiId, "human:" + victimId, payload);
        }

        private void SendAiDeath(string aiId, Avatar avatar, BasePlayer killer, HitInfo info = null)
        {
            if (!config.ReportAiDeaths) return;
            var position = avatar?.Entity != null ? avatar.Entity.transform.position : Vector3.zero;
            ulong killerId = 0UL;
            if (killer != null) killerId = killer.userID;
            var payload = new Dictionary<string, object>
            {
                ["ai_id"] = aiId,
                ["killed_by"] = killer != null ? "human:" + killerId : "world",
                ["killer_id"] = killerId,
                ["killer_name"] = killer?.displayName ?? "",
                ["death_cause"] = killer != null ? "combat" : "world",
                ["weapon"] = WeaponName(info),
                ["loot_items"] = LootCount(avatar?.Entity as BasePlayer),
                ["damage_dealt"] = avatar?.DamageDealt ?? 0f,
                ["fight_duration_seconds"] = FightSeconds(avatar),
                ["position"] = new[] { position.x, position.y, position.z },
            };
            QueueGenesisEvent("ai_died", aiId, killer != null ? "human:" + killerId : "world", payload);
        }

        private void QueueGenesisEvent(string kind, string actor, string target, Dictionary<string, object> payload)
        {
            if (string.IsNullOrEmpty(config.GenesisEventUrl)) return;
            var body = new Dictionary<string, object>
            {
                ["kind"] = kind,
                ["actor"] = actor ?? "",
                ["target"] = target ?? "",
                ["server_id"] = config.ServerId ?? "",
                ["visibility"] = "public",
                ["payload"] = payload ?? new Dictionary<string, object>(),
            };
            var url = config.GenesisEventUrl;
            var token = config.GenesisEventToken;
            var timeout = Math.Max(1, config.ActionAckTimeoutSeconds);
            ThreadPool.QueueUserWorkItem(_ => PostGenesisEvent(url, token, timeout, body));
        }

        private void PostGenesisEvent(string url, string token, int timeoutSeconds, Dictionary<string, object> payload)
        {
            try
            {
                using (var cancellation = new CancellationTokenSource(TimeSpan.FromSeconds(timeoutSeconds)))
                using (var request = new HttpRequestMessage(HttpMethod.Post, url))
                {
                    request.Content = new StringContent(
                        JsonConvert.SerializeObject(payload),
                        Encoding.UTF8,
                        "application/json"
                    );
                    if (!string.IsNullOrEmpty(token))
                    {
                        request.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", token);
                    }
                    using (var response = ackClient.SendAsync(request, cancellation.Token).GetAwaiter().GetResult())
                    {
                        if (!response.IsSuccessStatusCode)
                        {
                            PrintWarning($"KobaGenesisAgent event report returned HTTP {(int)response.StatusCode}.");
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent event report failed: {ex.Message}");
            }
        }

        private BaseEntity CreateAvatar(BridgePlayer player)
        {
            var legacySpawn = new Vector3(config.SpawnX, config.SpawnY, config.SpawnZ);
            var entity = GameManager.server.CreateEntity(config.Prefab, RandomPoint(legacySpawn), Quaternion.identity);
            if (entity == null)
            {
                PrintWarning($"KobaGenesisAgent could not create avatar prefab {config.Prefab}.");
                return null;
            }
            var playerEntity = entity as BasePlayer;
            if (config.SpawnOnBeach)
            {
                if (playerEntity == null)
                {
                    PrintWarning($"KobaGenesisAgent beach spawn requires a player prefab, got {config.Prefab}.");
                    entity.Kill();
                    return null;
                }
                var spawn = FindBeachSpawn(playerEntity);
                if (spawn == null)
                {
                    PrintWarning("KobaGenesisAgent could not resolve a beach spawn point.");
                    entity.Kill();
                    return null;
                }
                entity.transform.position = spawn.pos;
                entity.transform.rotation = spawn.rot;
            }
            entity.Spawn();
            entity.enableSaving = false;
            if (playerEntity != null) GiveStarterItems(playerEntity);
            return entity;
        }

        private BasePlayer.SpawnPoint FindBeachSpawn(BasePlayer player)
        {
            try
            {
                var spawn = ServerMgr.FindSpawnPoint(player, 0UL);
                if (spawn != null) return spawn;
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent vanilla spawn lookup failed: {ex.Message}");
            }
            try
            {
                return SpawnHandler.GetSpawnPoint();
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent fallback spawn lookup failed: {ex.Message}");
                return null;
            }
        }

        private void GiveStarterItems(BasePlayer player)
        {
            var belt = player?.inventory?.containerBelt;
            if (belt == null) return;
            // Remove any prefab/NPC loadout so the AI starts with only the configured starter kit.
            player.inventory.Strip();
            player.inventory.containerBelt?.Clear();
            player.inventory.containerMain?.Clear();
            Item first = null;
            foreach (var shortname in config.StarterItems ?? new List<string>())
            {
                if (string.IsNullOrEmpty(shortname)) continue;
                var item = ItemManager.CreateByName(shortname, 1);
                if (item == null)
                {
                    PrintWarning($"KobaGenesisAgent could not create starter item {shortname}.");
                    continue;
                }
                if (!player.inventory.GiveItem(item, belt))
                {
                    PrintWarning($"KobaGenesisAgent could not place starter item {shortname} in the belt.");
                }
                else if (first == null)
                {
                    first = item;
                }
            }
            foreach (var ammo in config.StarterAmmo ?? new Dictionary<string, int>())
            {
                if (string.IsNullOrEmpty(ammo.Key) || ammo.Value <= 0) continue;
                var item = ItemManager.CreateByName(ammo.Key, ammo.Value);
                if (item == null)
                {
                    PrintWarning($"KobaGenesisAgent could not create starter ammo {ammo.Key}.");
                    continue;
                }
                if (!player.inventory.GiveItem(item, player.inventory.containerMain)
                    && !player.inventory.GiveItem(item, belt))
                {
                    PrintWarning($"KobaGenesisAgent could not place starter ammo {ammo.Key}.");
                }
            }
            if (first != null) player.UpdateActiveItem(first.uid);
        }

        private Vector3 RandomPoint(Vector3 origin)
        {
            var angle = random.NextDouble() * Math.PI * 2.0;
            var distance = 4.0 + random.NextDouble() * Math.Max(4.0, config.SpawnRadius - 4.0);
            return new Vector3(
                origin.x + (float)Math.Cos(angle) * (float)distance,
                origin.y,
                origin.z + (float)Math.Sin(angle) * (float)distance
            );
        }

        private void MoveAvatars()
        {
            foreach (var avatar in avatars.Values)
            {
                var entity = avatar?.Entity;
                if (entity == null || entity.IsDestroyed) continue;
                var player = entity as BasePlayer;
                if (player != null && player.IsDead()) continue;
                var position = entity.transform.position;
                var offset = avatar.Target - position;
                var arrived = offset.sqrMagnitude < 0.25f;
                if (arrived)
                {
                    avatar.Target = RandomPoint(avatar.Home);
                }
                if (TryNavigate(entity, avatar.Target)) continue;
                if (arrived) continue;
                entity.transform.position = position + offset.normalized * config.MoveSpeed;
            }
        }

        private bool TryNavigate(BaseEntity entity, Vector3 destination)
        {
            if (!config.UseNavmesh || entity == null) return false;
            var navigator = entity.GetComponent<BaseNavigator>();
            if (navigator == null) return false;
            navigator.SetNavMeshEnabled(true);
            return navigator.SetDestination(destination, config.NavmeshSpeedFraction);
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

        private static string CostsText(BridgeEvent item)
        {
            if (item.Payload == null || !item.Payload.TryGetValue("costs", out var raw) || raw == null) return string.Empty;
            var costs = JsonConvert.DeserializeObject<Dictionary<string, double>>(JsonConvert.SerializeObject(raw));
            if (costs == null) return string.Empty;
            return string.Join(";", costs.OrderBy(pair => pair.Key, StringComparer.Ordinal)
                .Select(pair => pair.Key + "=" + pair.Value.ToString("0.000000", CultureInfo.InvariantCulture)));
        }

        private string CanonicalCommand(BridgeEvent item, string aiId, string target, int quantity)
        {
            var auth = item.Auth;
            return string.Join("|", new[]
            {
                item.CommandId ?? string.Empty,
                item.ServerId ?? string.Empty,
                aiId ?? string.Empty,
                target ?? string.Empty,
                quantity.ToString(CultureInfo.InvariantCulture),
                CostsText(item),
                (auth != null ? auth.IssuedAt : 0).ToString(CultureInfo.InvariantCulture),
                (auth != null ? auth.ExpiresAt : 0).ToString(CultureInfo.InvariantCulture),
                auth != null ? (auth.Nonce ?? string.Empty) : string.Empty,
            });
        }

        private static bool FixedEquals(string left, string right)
        {
            if (left == null || right == null || left.Length != right.Length) return false;
            var difference = 0;
            for (var index = 0; index < left.Length; index++) difference |= left[index] ^ right[index];
            return difference == 0;
        }

        private string VerifyCommand(BridgeEvent item, string aiId, string target, int quantity)
        {
            if (string.IsNullOrEmpty(config.CommandSigningSecret))
            {
                return config.RequireSignedCommands ? "signing_secret_missing" : string.Empty;
            }
            if (item.Auth == null)
            {
                return "missing_auth";
            }
            if (item.Auth.Version != 1 || string.IsNullOrEmpty(item.Auth.Nonce) || string.IsNullOrEmpty(item.Auth.Signature))
            {
                return "invalid_auth";
            }
            var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            if (item.Auth.IssuedAt > now + 5) return "not_yet_valid";
            if (item.Auth.IssuedAt < now - config.CommandMaxAgeSeconds) return "stale";
            if (item.Auth.ExpiresAt < now) return "expired";
            if (seenNonces.Contains(item.Auth.Nonce)) return "replayed_nonce";
            using (var hmac = new HMACSHA256(Encoding.UTF8.GetBytes(config.CommandSigningSecret)))
            {
                var digest = hmac.ComputeHash(Encoding.UTF8.GetBytes(CanonicalCommand(item, aiId, target, quantity)));
                var expected = BitConverter.ToString(digest).Replace("-", string.Empty).ToLowerInvariant();
                if (!FixedEquals(expected, item.Auth.Signature.ToLowerInvariant())) return "bad_signature";
            }
            seenNonces.Add(item.Auth.Nonce);
            return string.Empty;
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

        private static string GradeName(BuildingGrade.Enum grade)
        {
            if (grade == BuildingGrade.Enum.Twigs) return "twig";
            if (grade == BuildingGrade.Enum.Wood) return "wood";
            if (grade == BuildingGrade.Enum.Stone) return "stone";
            if (grade == BuildingGrade.Enum.Metal) return "metal";
            if (grade == BuildingGrade.Enum.TopTier) return "armored";
            return "";
        }

        private bool IsAllowedTarget(string target)
        {
            var normalized = (target ?? string.Empty).ToLowerInvariant();
            if (string.IsNullOrEmpty(normalized) || config.AllowedActionTargets == null) return false;
            return config.AllowedActionTargets.Any(prefix =>
                !string.IsNullOrEmpty(prefix) && normalized.StartsWith(prefix.ToLowerInvariant(), StringComparison.Ordinal));
        }

        private bool IsAuthorizedOwner(BaseEntity entity, BridgePlayer player, string target = "")
        {
            if (entity == null) return false;
            if (!string.IsNullOrEmpty(target) && !IsAllowedTarget(target)) return false;
            if (player != null && player.BaseOwnerId != 0 && entity.OwnerID == player.BaseOwnerId) return true;
            if (player != null && player.BaseAuthorizedUserIds != null
                && player.BaseAuthorizedUserIds.Contains(entity.OwnerID)) return true;
            if (config.ExecutorOwnerId != 0 && entity.OwnerID == config.ExecutorOwnerId) return true;
            if (config.AuthorizedBaseOwnerIds != null
                && config.AuthorizedBaseOwnerIds.Contains(entity.OwnerID)) return true;
            if (player != null && player.BaseTeamId != 0)
            {
                var teamAllowed = config.AuthorizedTeamIds == null || config.AuthorizedTeamIds.Count == 0
                    || config.AuthorizedTeamIds.Contains(player.BaseTeamId);
                if (teamAllowed)
                {
                    var owner = BasePlayer.FindByID(entity.OwnerID);
                    if (owner != null && owner.currentTeam != 0 && owner.currentTeam == player.BaseTeamId) return true;
                }
            }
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
            if (string.IsNullOrEmpty(actionReceiptPath)) return;
            LoadActionReceiptFile(actionReceiptPath);
            LoadActionReceiptFile(actionReceiptPath + ".1");
        }

        private void LoadActionReceiptFile(string path)
        {
            if (!File.Exists(path)) return;
            string[] lines;
            try
            {
                lines = File.ReadAllLines(path);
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
                        if (!string.IsNullOrEmpty(receipt.Nonce)) seenNonces.Add(receipt.Nonce);
                    }
                }
                catch (Exception ex)
                {
                    PrintWarning($"KobaGenesisAgent ignored an action receipt: {ex.Message}");
                }
            }
        }

        private void RecordAction(
            BridgeEvent item,
            string aiId,
            string target,
            int quantity,
            bool applied,
            string reason,
            string baseTier = "",
            Dictionary<string, int> craftedItems = null,
            string placement = "")
        {
            var receipt = new ActionReceipt
            {
                Key = ActionKey(item, aiId, target),
                Tick = item.Tick,
                Kind = item.Kind ?? "",
                AiId = aiId,
                Target = target ?? "",
                Quantity = quantity,
                CommandId = ActionCommandId(item),
                Nonce = item.Auth != null ? item.Auth.Nonce : "",
                Applied = applied,
                Reason = reason ?? "",
                BaseTier = baseTier ?? "",
                CraftedItems = craftedItems ?? new Dictionary<string, int>(),
                Placement = placement ?? "",
                RecordedUtc = DateTime.UtcNow.ToString("o"),
            };
            if (!string.IsNullOrEmpty(actionReceiptPath))
            {
                try
                {
                    var directory = Path.GetDirectoryName(actionReceiptPath);
                    if (!string.IsNullOrEmpty(directory)) Directory.CreateDirectory(directory);
                    if (File.Exists(actionReceiptPath)
                        && new FileInfo(actionReceiptPath).Length >= config.ActionReceiptMaxBytes)
                    {
                        var rotated = actionReceiptPath + ".1";
                        if (File.Exists(rotated)) File.Delete(rotated);
                        File.Move(actionReceiptPath, rotated);
                    }
                    File.AppendAllText(actionReceiptPath, JsonConvert.SerializeObject(receipt) + Environment.NewLine);
                }
                catch (Exception ex)
                {
                    PrintWarning($"KobaGenesisAgent could not persist an action receipt: {ex.Message}");
                }
            }
            QueueActionAck(item, aiId, target, quantity, applied, reason, baseTier, craftedItems, placement);
        }

        private void QueueActionAck(
            BridgeEvent item,
            string aiId,
            string target,
            int quantity,
            bool applied,
            string reason,
            string baseTier,
            Dictionary<string, int> craftedItems,
            string placement)
        {
            if (string.IsNullOrEmpty(config.ActionAckUrl)) return;
            var commandId = ActionCommandId(item);
            if (string.IsNullOrEmpty(commandId)) return;
            var payload = new Dictionary<string, object>
            {
                ["command_id"] = commandId,
                ["result"] = applied ? "applied" : "rejected",
                ["tick"] = item.Tick,
                ["ai_id"] = aiId ?? "",
                ["server_id"] = item.ServerId ?? "",
                ["target"] = target ?? "",
                ["quantity"] = quantity,
                ["reason"] = reason ?? "",
            };
            if (!string.IsNullOrEmpty(baseTier)) payload["base_tier"] = baseTier;
            if (!string.IsNullOrEmpty(placement)) payload["placement"] = placement;
            if (craftedItems != null && craftedItems.Count > 0) payload["crafted_items"] = craftedItems;
            var url = config.ActionAckUrl;
            var token = config.ActionAckToken;
            var timeout = Math.Max(1, config.ActionAckTimeoutSeconds);
            ThreadPool.QueueUserWorkItem(_ => PostActionAck(url, token, timeout, payload));
        }

        private void PostActionAck(string url, string token, int timeoutSeconds, Dictionary<string, object> payload)
        {
            try
            {
                using (var cancellation = new CancellationTokenSource(TimeSpan.FromSeconds(timeoutSeconds)))
                using (var request = new HttpRequestMessage(HttpMethod.Post, url))
                {
                    request.Content = new StringContent(
                        JsonConvert.SerializeObject(payload),
                        Encoding.UTF8,
                        "application/json"
                    );
                    if (!string.IsNullOrEmpty(token))
                    {
                        request.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", token);
                    }
                    using (var response = ackClient.SendAsync(request, cancellation.Token).GetAwaiter().GetResult())
                    {
                        if (!response.IsSuccessStatusCode)
                        {
                            PrintWarning($"KobaGenesisAgent action acknowledgement returned HTTP {(int)response.StatusCode}.");
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                PrintWarning($"KobaGenesisAgent action acknowledgement failed: {ex.Message}");
            }
        }

        private bool ApplyBaseUpgrade(Avatar avatar, BridgePlayer player, BridgeEvent item)
        {
            var grade = GradeFor(PayloadString(item.Payload, "target", "target_piece"));
            if (grade == BuildingGrade.Enum.None) return false;
            var position = ActionPosition(avatar, player);
            var block = NearbyBuilding(position);
            var target = PayloadString(item.Payload, "target", "target_piece");
            if (block == null || !IsAuthorizedOwner(block, player, target)) return false;
            block.SetGrade(grade);
            block.UpdateGrade();
            return true;
        }

        private bool ApplyExpansion(Avatar avatar, BridgePlayer player, BridgeEvent item)
        {
            if (string.IsNullOrEmpty(config.ExpansionPrefab)) return false;
            var position = ActionPosition(avatar, player);
            var anchor = NearbyBuilding(position);
            var target = PayloadString(item.Payload, "target", "target_piece");
            if (anchor != null && !IsAuthorizedOwner(anchor, player, target)) return false;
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

        private bool ApplyCraft(Avatar avatar, BridgePlayer player, BridgeEvent item, out string placement)
        {
            placement = "";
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
                    && IsAuthorizedOwner(candidate, player))
                .OrderBy(candidate => Vector3.Distance(candidate.transform.position, position))
                .FirstOrDefault();
            if (container != null)
            {
                if (container.inventory.GiveItem(crafted))
                {
                    placement = "base_storage";
                    return true;
                }
            }
            crafted.Drop(position + Vector3.up, Vector3.zero);
            placement = "dropped";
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
                var authError = VerifyCommand(item, aiId, target, quantity);
                if (!string.IsNullOrEmpty(authError))
                {
                    PrintWarning($"[KOBA AI] executor rejected {item.Kind} for {aiId}: {authError}");
                    RecordAction(item, aiId, target, quantity, false, authError);
                    continue;
                }
                BridgePlayer player;
                bridgePlayers.TryGetValue(aiId, out player);
                bool applied;
                string placement = "";
                if (item.Kind == "base_upgrade_chosen")
                {
                    applied = ApplyBaseUpgrade(avatar, player, item);
                    if (applied) placement = "base_core";
                }
                else if (item.Kind == "base_expansion_chosen")
                {
                    applied = ApplyExpansion(avatar, player, item);
                    if (applied) placement = "base_expansion";
                }
                else
                {
                    applied = ApplyCraft(avatar, player, item, out placement);
                }
                if (!applied)
                {
                    PrintWarning($"[KOBA AI] executor rejected {item.Kind} for {aiId} target {target}");
                    RecordAction(item, aiId, target, quantity, false, "rejected");
                }
                else
                {
                    executedActions.Add(key);
                    var baseTier = item.Kind == "base_upgrade_chosen"
                        ? GradeName(GradeFor(target))
                        : "";
                    var craftedItems = item.Kind == "craft_decided"
                        ? new Dictionary<string, int> { [PayloadString(item.Payload, "item_shortname", "item")] = quantity }
                        : null;
                    RecordAction(
                        item,
                        aiId,
                        target,
                        quantity,
                        true,
                        "applied",
                        baseTier,
                        craftedItems,
                        placement
                    );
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
