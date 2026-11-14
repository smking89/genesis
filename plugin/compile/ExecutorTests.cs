using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Oxide.Plugins;
using UnityEngine;

internal static class ExecutorTests
{
    private static int failures;

    private static int Main()
    {
        var root = Path.Combine(Path.GetTempPath(), "koba-genesis-executor-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        try
        {
            FailClosedOwner(root);
            CommandIdDeduplication(root);
            ReceiptReloadAfterRestart(root);
            RejectedUnsupportedAction(root);
            CraftInsertion(root);
            CraftDropFallback(root);
            ActionAckPosted(root);
            BeachSpawnAndStarterItems(root);
            DeathAndRespawn(root);
            AiCombatKillsHuman(root);
            AiCombatGuardsLineOfSightAndSafezones(root);
            AiUsesNavmesh(root);
            AiUsesEquippedProjectile(root);
            AiSpawnProtectionAndPve(root);
            AiCachesLineOfSightAndLeashes(root);
            AiReportsCombatTelemetry(root);
            AiDeathReported(root);
            BridgeAliasesAreCanonicalized();
        }
        finally
        {
            try { Directory.Delete(root, true); } catch { }
        }
        Console.WriteLine(failures == 0 ? "executor tests passed" : $"{failures} executor test(s) failed");
        return failures == 0 ? 0 : 1;
    }

    private static void FailClosedOwner(string root)
    {
        var agent = NewAgent(Path.Combine(root, "closed.jsonl"), ownerId: 9001, allowUnowned: false);
        var block = NewBlock(ownerId: 0);
        AddAvatar(agent, "ai:closed", 0, 0, 0);
        Invoke(agent, MakeEvent("base_upgrade_chosen", "cmd-closed", "base.core.wood", "ai:closed"));
        Check("unowned structure is rejected by default", block.UpgradeCount == 0);
        Check("rejected action writes a receipt", File.Exists(Path.Combine(root, "closed.jsonl")));
    }

    private static void CommandIdDeduplication(string root)
    {
        var agent = NewAgent(Path.Combine(root, "dedupe.jsonl"), ownerId: 7, allowUnowned: false);
        var block = NewBlock(ownerId: 7);
        AddAvatar(agent, "ai:dedupe", 0, 0, 0);
        var item = MakeEvent("base_upgrade_chosen", "cmd-same", "base.core.wood", "ai:dedupe");
        Invoke(agent, item);
        Invoke(agent, item);
        Check("command id deduplicates one upgrade", block.UpgradeCount == 1);
    }

    private static void ReceiptReloadAfterRestart(string root)
    {
        var path = Path.Combine(root, "restart.jsonl");
        var first = NewAgent(path, ownerId: 7, allowUnowned: false);
        var block = NewBlock(ownerId: 7);
        AddAvatar(first, "ai:restart", 0, 0, 0);
        var item = MakeEvent("base_upgrade_chosen", "cmd-restart", "base.core.wood", "ai:restart");
        Invoke(first, item);

        var restarted = NewAgent(path, ownerId: 7, allowUnowned: false);
        AddAvatar(restarted, "ai:restart", 0, 0, 0);
        Invoke(restarted, item);
        Check("receipt reload prevents replay after restart", block.UpgradeCount == 1);
    }

    private static void RejectedUnsupportedAction(string root)
    {
        var agent = NewAgent(Path.Combine(root, "unsupported.jsonl"), ownerId: 7, allowUnowned: false);
        var block = NewBlock(ownerId: 7);
        AddAvatar(agent, "ai:unsupported", 0, 0, 0);
        Invoke(agent, MakeEvent("base_upgrade_chosen", "cmd-door", "base.door.wood", "ai:unsupported"));
        Check("unsupported door target does not mutate a core block", block.UpgradeCount == 0);
    }

    private static void CraftInsertion(string root)
    {
        var agent = NewAgent(Path.Combine(root, "craft.jsonl"), ownerId: 7, allowUnowned: false);
        var block = NewBlock(ownerId: 7);
        var container = new StorageContainer { OwnerID = 7 };
        container.transform.position = new Vector3(0, 0, 0);
        BaseNetworkable.serverEntities = new BaseNetworkable[] { block, container };
        ItemManager.ItemFactory = (shortname, amount) => new Item { amount = amount };
        AddAvatar(agent, "ai:craft", 0, 0, 0);
        Invoke(agent, MakeEvent("craft_decided", "cmd-craft", "ammo.rifle", "ai:craft", quantity: 3));
        Check("craft inserts into an authorized container", container.inventory.items.Count == 1);
        Check("craft preserves quantity", container.inventory.items.Count == 1 && container.inventory.items[0].amount == 3);
    }

    private static void CraftDropFallback(string root)
    {
        var agent = NewAgent(Path.Combine(root, "drop.jsonl"), ownerId: 7, allowUnowned: false);
        var block = NewBlock(ownerId: 7);
        BaseNetworkable.serverEntities = new BaseNetworkable[] { block };
        Item created = null;
        ItemManager.ItemFactory = (shortname, amount) => created = new Item { amount = amount };
        AddAvatar(agent, "ai:drop", 0, 0, 0);
        Invoke(agent, MakeEvent("craft_decided", "cmd-drop", "ammo.rifle", "ai:drop", quantity: 2));
        Check("craft drops when no authorized container exists", created != null && created.Dropped);
    }

    private static void ActionAckPosted(string root)
    {
        var probe = new TcpListener(IPAddress.Loopback, 0);
        probe.Start();
        var port = ((IPEndPoint)probe.LocalEndpoint).Port;
        probe.Stop();

        using (var listener = new HttpListener())
        {
            listener.Prefixes.Add($"http://127.0.0.1:{port}/");
            listener.Start();
            string body = null;
            string authorization = null;
            var received = new ManualResetEventSlim();
            var server = Task.Run(() =>
            {
                try
                {
                    var context = listener.GetContext();
                    authorization = context.Request.Headers["Authorization"];
                    using (var reader = new StreamReader(context.Request.InputStream, Encoding.UTF8))
                    {
                        body = reader.ReadToEnd();
                    }
                    context.Response.StatusCode = 200;
                    context.Response.Close();
                }
                catch
                {
                    // Listener shutdown is expected after the assertion window.
                }
                finally
                {
                    received.Set();
                }
            });

            var agent = NewAgent(Path.Combine(root, "ack.jsonl"), ownerId: 7, allowUnowned: false);
            var config = Get(agent, "config");
            Set(config, "ActionAckUrl", $"http://127.0.0.1:{port}/v1/action/ack");
            Set(config, "ActionAckToken", "test-token");
            Set(config, "ActionAckTimeoutSeconds", 3);
            NewBlock(ownerId: 7);
            AddAvatar(agent, "ai:ack", 0, 0, 0);
            Invoke(agent, MakeEvent("base_upgrade_chosen", "cmd-ack", "base.core.wood", "ai:ack"));

            Check("ack request is posted", received.Wait(3000));
            Check("ack carries the operator token", authorization == "Bearer test-token");
            Check("ack reports applied", body != null && body.Contains("\"result\":\"applied\""));
            Check("ack reports the applied base tier", body != null && body.Contains("\"base_tier\":\"wood\""));
            server.Wait(1000);
            listener.Stop();
        }
    }

    private static void BeachSpawnAndStarterItems(string root)
    {
        var agent = NewAgent(Path.Combine(root, "spawn.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "StarterItems", new List<string> { "rock", "torch" });
        ServerMgr.BeachSpawn = new Vector3(321f, 2f, 123f);
        GameManager.EntityFactory = (prefab, position, rotation) =>
        {
            var spawned = new BasePlayer { OwnerID = 7 };
            spawned.inventory.containerBelt.items.Add(new Item { amount = 1, shortname = "pistol" });
            return spawned;
        };
        ItemManager.ItemFactory = (shortname, amount) => new Item { amount = amount, shortname = shortname };

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:spawn");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var entity = InvokeResult(agent, "CreateAvatar", player) as BaseEntity;
        var basePlayer = entity as BasePlayer;
        Check("avatar spawns at the server beach point",
            entity != null
            && Math.Abs(entity.transform.position.x - 321f) < 0.01f
            && Math.Abs(entity.transform.position.y - 2f) < 0.01f
            && Math.Abs(entity.transform.position.z - 123f) < 0.01f);
        Check("new AI starts with rock and torch in the belt",
            basePlayer != null
            && basePlayer.inventory.containerBelt.items.Select(item => item.shortname).SequenceEqual(new[] { "rock", "torch" }));
    }

    private static void DeathAndRespawn(string root)
    {
        var agent = NewAgent(Path.Combine(root, "respawn.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "RespawnSeconds", 5f);
        Set(config, "StarterItems", new List<string> { "rock", "torch" });
        ServerMgr.BeachSpawn = new Vector3(111f, 3f, 222f);
        var spawnCount = 0;
        GameManager.EntityFactory = (prefab, position, rotation) =>
        {
            spawnCount++;
            var spawned = new BasePlayer { OwnerID = 7 };
            spawned.inventory.containerBelt.items.Add(new Item { amount = 1, shortname = "pistol" });
            return spawned;
        };
        ItemManager.ItemFactory = (shortname, amount) => new Item { amount = amount, shortname = shortname };

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:respawn");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);

        InvokeResult(agent, "Reconcile", players);
        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:respawn"];
        var first = (BasePlayer)Get(avatar, "Entity");
        Check("AI spawns before death", first != null && spawnCount == 1);

        first.Dead = true;
        InvokePrivate(agent, "RespawnAvatars");
        Check("killed AI waits for its respawn delay", spawnCount == 1);

        Set(avatar, "RespawnAtUtc", DateTime.UtcNow.AddSeconds(-1));
        InvokePrivate(agent, "RespawnAvatars");
        var secondAvatar = avatars["ai:respawn"];
        var second = (BasePlayer)Get(secondAvatar, "Entity");
        Check("killed AI respawns at the beach",
            second != null
            && !ReferenceEquals(first, second)
            && spawnCount == 2
            && Math.Abs(second.transform.position.x - 111f) < 0.01f
            && Math.Abs(second.transform.position.y - 3f) < 0.01f
            && Math.Abs(second.transform.position.z - 222f) < 0.01f);
        Check("respawned AI starts with rock and torch only",
            second != null
            && second.inventory.containerBelt.items.Select(item => item.shortname).SequenceEqual(new[] { "rock", "torch" }));
    }

    private static void AiCombatKillsHuman(string root)
    {
        var agent = NewAgent(Path.Combine(root, "combat.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "CombatEnabled", true);
        Set(config, "CombatRange", 3f);
        Set(config, "AggroRange", 12f);
        Set(config, "CombatDamage", 60f);
        Set(config, "CombatIntervalSeconds", 0.25f);
        Set(config, "SpawnProtectionSeconds", 0f);
        Set(config, "StarterItems", new List<string> { "rock", "torch" });
        ServerMgr.BeachSpawn = new Vector3(10f, 2f, 10f);
        GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
        ItemManager.ItemFactory = CreateStarterItem;
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:combat");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);
        InvokeResult(agent, "Reconcile", players);

        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:combat"];
        var attacker = (BasePlayer)Get(avatar, "Entity");
        var melee = attacker.inventory.containerBelt.items[0].GetHeldEntity() as BaseMelee;
        var victim = new BasePlayer
        {
            userID = 76561198000000001UL,
            displayName = "Raider",
            IsNpc = false,
            IsConnected = true,
            health = 40f,
        };
        victim.transform.position = attacker.transform.position;
        BasePlayer.activePlayerList = new BasePlayer[] { victim };

        InvokePrivate(agent, "CombatAvatars");
        Check("AI attacks a nearby human", victim.health < 40f || victim.IsDead());
        Check("AI can kill a nearby human", victim.IsDead());
        Check("AI attacks through the equipped melee weapon", melee != null && melee.AttackCount > 0);
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
    }

    private static void AiCombatGuardsLineOfSightAndSafezones(string root)
    {
        var agent = NewAgent(Path.Combine(root, "lineofsight.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "CombatEnabled", true);
        Set(config, "CombatRange", 3f);
        Set(config, "AggroRange", 12f);
        Set(config, "CombatDamage", 60f);
        Set(config, "CombatIntervalSeconds", 0.25f);
        Set(config, "SpawnProtectionSeconds", 0f);
        Set(config, "RequireLineOfSight", true);
        Set(config, "GuardSafezones", true);
        Set(config, "StarterItems", new List<string> { "rock", "torch" });
        ServerMgr.BeachSpawn = new Vector3(20f, 2f, 20f);
        GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
        ItemManager.ItemFactory = CreateStarterItem;
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:los");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);
        InvokeResult(agent, "Reconcile", players);

        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:los"];
        var attacker = (BasePlayer)Get(avatar, "Entity");
        var victim = new BasePlayer
        {
            userID = 76561198000000003UL,
            displayName = "Raider",
            IsNpc = false,
            IsConnected = true,
            health = 40f,
        };
        victim.transform.position = attacker.transform.position;
        BasePlayer.activePlayerList = new BasePlayer[] { victim };

        BaseEntity.VisibilityCheck = (entity, origin, destination) => false;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack through walls", victim.health == 40f);

        BaseEntity.VisibilityCheck = null;
        victim.SafeZone = true;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack a player inside a safezone", victim.health == 40f);

        victim.SafeZone = false;
        victim.BuildingBlocked = true;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack inside building privilege", victim.health == 40f);

        victim.BuildingBlocked = false;
        victim.NoRespawnZone = true;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack inside a no-respawn monument zone", victim.health == 40f);

        victim.NoRespawnZone = false;
        Oxide.Plugins.TerrainMeta.Path.Monuments.Add(new MonumentInfo { IsSafeZone = true, InBounds = true });
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack inside a monument safezone", victim.health == 40f);
        Oxide.Plugins.TerrainMeta.Path.Monuments.Clear();

        InvokePrivate(agent, "CombatAvatars");
        Check("AI attacks once line of sight and safezone allow it", victim.health < 40f);
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
        BaseEntity.VisibilityCheck = null;
    }

    private static void AiUsesNavmesh(string root)
    {
        var agent = NewAgent(Path.Combine(root, "navmesh.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "UseNavmesh", true);
        var navigator = new BaseNavigator();
        BaseNetworkable.ComponentFactory = (entity, type) => type == typeof(BaseNavigator) ? navigator : null;
        AddAvatar(agent, "ai:nav", 10f, 2f, 10f);
        InvokePrivate(agent, "MoveAvatars");
        Check("AI navmesh receives a path destination", navigator.DestinationCalls > 0);
        Check("AI navmesh is enabled for pursuit", navigator.NavMeshEnabled);
        BaseNetworkable.ComponentFactory = null;
    }

    private static void AiUsesEquippedProjectile(string root)
    {
        var agent = NewAgent(Path.Combine(root, "projectile.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "CombatEnabled", true);
        Set(config, "CombatRange", 3f);
        Set(config, "AggroRange", 12f);
        Set(config, "CombatIntervalSeconds", 0.25f);
        Set(config, "SpawnProtectionSeconds", 0f);
        Set(config, "StarterItems", new List<string> { "rifle" });
        ServerMgr.BeachSpawn = new Vector3(30f, 2f, 30f);
        GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
        ItemManager.ItemFactory = (shortname, amount) =>
        {
            var item = new Item
            {
                amount = amount,
                shortname = shortname,
                info = new ItemDefinition { itemid = shortname == "ammo.rifle" ? 1 : 2, shortname = shortname },
            };
            if (shortname == "rifle")
            {
                item.HeldEntity = new BaseProjectile
                {
                    ShortPrefabName = shortname,
                    primaryMagazine = new Magazine
                    {
                        capacity = 30,
                        ammoType = new ItemDefinition { itemid = 1, shortname = "ammo.rifle" },
                    },
                };
            }
            return item;
        };
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:projectile");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);
        InvokeResult(agent, "Reconcile", players);

        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:projectile"];
        var attacker = (BasePlayer)Get(avatar, "Entity");
        var projectile = attacker.inventory.containerBelt.items[0].GetHeldEntity() as BaseProjectile;
        if (projectile?.primaryMagazine != null) projectile.primaryMagazine.contents = 0;
        var starterAmmo = attacker.inventory.containerMain.items.Count;
        var victim = new BasePlayer
        {
            userID = 76561198000000004UL,
            displayName = "Raider",
            IsNpc = false,
            IsConnected = true,
            health = 40f,
        };
        victim.transform.position = attacker.transform.position;
        BasePlayer.activePlayerList = new BasePlayer[] { victim };

        InvokePrivate(agent, "CombatAvatars");
        Check("AI receives starter ammo", starterAmmo > 0);
        Check("AI fires an equipped projectile", projectile != null && projectile.ShotsFired > 0);
        Check("AI reloads an empty equipped projectile", projectile != null && projectile.ReloadCount > 0);
        Check("AI consumes reserve ammo on reload", attacker.inventory.GetAmount(1) == 30);
        var attack = typeof(KobaGenesisAgent).GetMethod("AttackWithWeapon", BindingFlags.Instance | BindingFlags.NonPublic);
        var reserveStack = attacker.inventory.containerMain.items.First(item => item.info != null && item.info.itemid == 1);
        reserveStack.amount = 7;
        projectile.primaryMagazine.contents = 0;
        attack.Invoke(agent, new object[] { attacker, victim });
        Check("AI loads a partial reserve", attacker.inventory.GetAmount(1) == 0 && projectile.primaryMagazine.contents == 7);
        var healthBeforeDryFire = victim.health;
        var reloadsAtEmpty = projectile.ReloadCount;
        projectile.primaryMagazine.contents = 0;
        attack.Invoke(agent, new object[] { attacker, victim });
        Check(
            "AI dry-fires without reloading an exhausted reserve",
            attacker.inventory.GetAmount(1) == 0
            && projectile.primaryMagazine.contents == 0
            && projectile.ReloadCount == reloadsAtEmpty
            && victim.health == healthBeforeDryFire);
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
    }

    private static void AiSpawnProtectionAndPve(string root)
    {
        var agent = NewAgent(Path.Combine(root, "protection.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "CombatEnabled", true);
        Set(config, "CombatRange", 3f);
        Set(config, "AggroRange", 12f);
        Set(config, "CombatIntervalSeconds", 0.25f);
        Set(config, "SpawnProtectionSeconds", 60f);
        Set(config, "StarterItems", new List<string> { "rock" });
        ServerMgr.BeachSpawn = new Vector3(40f, 2f, 40f);
        GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
        ItemManager.ItemFactory = CreateStarterItem;
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:protection");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);
        InvokeResult(agent, "Reconcile", players);

        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:protection"];
        var attacker = (BasePlayer)Get(avatar, "Entity");
        var victim = new BasePlayer
        {
            userID = 76561198000000005UL,
            displayName = "Raider",
            IsNpc = false,
            IsConnected = true,
            health = 40f,
        };
        victim.transform.position = attacker.transform.position;
        BasePlayer.activePlayerList = new BasePlayer[] { victim };

        InvokePrivate(agent, "CombatAvatars");
        Check("AI spawn protection blocks outgoing attacks", victim.health == 40f);
        var damage = new HitInfo();
        InvokeResult(agent, "OnEntityTakeDamage", attacker, damage);
        Check("AI spawn protection scales incoming damage to zero", damage.damageTypes.LastScale == 0f);

        Set(config, "SpawnProtectionSeconds", 0f);
        Set(config, "PveOnly", true);
        InvokePrivate(agent, "CombatAvatars");
        Check("PvE mode blocks AI attacks", victim.health == 40f);
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
    }

    private static void BridgeAliasesAreCanonicalized()
    {
        var method = typeof(KobaGenesisBridge).GetMethod(
            "CanonicalEventName",
            BindingFlags.Static | BindingFlags.NonPublic);
        Check("bridge alias helper exists", method != null);
        if (method == null) return;

        Check(
            "bridge canonicalizes legacy KOBA_ETERNAL aliases",
            (string)method.Invoke(null, new object[] { "KOBA_ETERNAL_STORY_ARC" }) == "GENESIS_STORY_ARC");
        Check(
            "bridge canonicalizes KOBA_GENESIS aliases",
            (string)method.Invoke(null, new object[] { "KOBA_GENESIS_RITUAL" }) == "GENESIS_RITUAL");
        Check(
            "bridge leaves canonical GENESIS names unchanged",
            (string)method.Invoke(null, new object[] { "GENESIS_RITUAL" }) == "GENESIS_RITUAL");
    }

    private static void AiCachesLineOfSightAndLeashes(string root)
    {
        var agent = NewAgent(Path.Combine(root, "los-cache.jsonl"), ownerId: 7, allowUnowned: false);
        var config = Get(agent, "config");
        Set(config, "SpawnOnBeach", true);
        Set(config, "CombatEnabled", true);
        Set(config, "CombatRange", 0.1f);
        Set(config, "AggroRange", 12f);
        Set(config, "CombatIntervalSeconds", 0.25f);
        Set(config, "SpawnProtectionSeconds", 0f);
        Set(config, "RequireLineOfSight", true);
        Set(config, "StarterItems", new List<string> { "rock" });
        ServerMgr.BeachSpawn = new Vector3(50f, 2f, 50f);
        GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
        ItemManager.ItemFactory = CreateStarterItem;
        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", "ai:los-cache");
        Set(player, "ServerId", "na-main");
        Set(player, "DeclaredAi", true);
        Set(player, "Status", "online");
        var listType = typeof(List<>).MakeGenericType(playerType);
        var players = (IList)Activator.CreateInstance(listType);
        players.Add(player);
        InvokeResult(agent, "Reconcile", players);

        var avatars = (IDictionary)Get(agent, "avatars");
        var avatar = avatars["ai:los-cache"];
        var attacker = (BasePlayer)Get(avatar, "Entity");
        var victim = new BasePlayer
        {
            userID = 76561198000000006UL,
            displayName = "Raider",
            IsNpc = false,
            IsConnected = true,
            health = 100f,
        };
        victim.transform.position = attacker.transform.position;
        BasePlayer.activePlayerList = new BasePlayer[] { victim };

        var checks = 0;
        BaseEntity.VisibilityCheck = (entity, origin, destination) =>
        {
            checks++;
            return false;
        };
        InvokePrivate(agent, "CombatAvatars");
        InvokePrivate(agent, "CombatAvatars");
        Check("AI caches line-of-sight raycasts per target", checks == 1);

        attacker.currentTeam = 99UL;
        victim.currentTeam = 99UL;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI does not attack a same-team human", victim.health == 100f);
        attacker.currentTeam = 0UL;
        victim.currentTeam = 0UL;

        Oxide.Plugins.TerrainMeta.Path.Monuments.Clear();
        TriggerSafeZone.allSafeZones.Add(new TriggerSafeZone());
        TriggerSafeZone.BoundsCheck = (bounds, combat) => true;
        InvokePrivate(agent, "CombatAvatars");
        Check("AI respects a safezone OBB edge overlap", victim.health == 100f);
        TriggerSafeZone.allSafeZones.Clear();
        TriggerSafeZone.BoundsCheck = null;

        Set(config, "LeashRange", 2f);
        victim.transform.position = attacker.transform.position + new Vector3(5f, 0f, 0f);
        InvokePrivate(agent, "CombatAvatars");
        Check("AI returns home when a target exceeds leash range", !(bool)Get(avatar, "InCombat"));
        Check("AI leash sends the avatar home",
            Vector3.Distance((Vector3)Get(avatar, "Target"), (Vector3)Get(avatar, "Home")) < 0.01f);

        BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
        BaseEntity.VisibilityCheck = null;
    }

    private static void AiReportsCombatTelemetry(string root)
    {
        var probe = new TcpListener(IPAddress.Loopback, 0);
        probe.Start();
        var port = ((IPEndPoint)probe.LocalEndpoint).Port;
        probe.Stop();

        using (var listener = new HttpListener())
        {
            listener.Prefixes.Add($"http://127.0.0.1:{port}/");
            listener.Start();
            string body = null;
            var received = new ManualResetEventSlim();
            var server = Task.Run(() =>
            {
                try
                {
                    var context = listener.GetContext();
                    using (var reader = new StreamReader(context.Request.InputStream, Encoding.UTF8))
                    {
                        body = reader.ReadToEnd();
                    }
                    context.Response.StatusCode = 200;
                    context.Response.Close();
                }
                catch
                {
                }
                finally
                {
                    received.Set();
                }
            });

            var agent = NewAgent(Path.Combine(root, "telemetry.jsonl"), ownerId: 7, allowUnowned: false);
            var config = Get(agent, "config");
            Set(config, "GenesisEventUrl", $"http://127.0.0.1:{port}/v1/event");
            Set(config, "ReportAiDeaths", true);
            Set(config, "ReportCombatTelemetry", false);
            Set(config, "ActionAckTimeoutSeconds", 3);
            Set(config, "SpawnOnBeach", true);
            Set(config, "CombatEnabled", true);
            Set(config, "CombatRange", 3f);
            Set(config, "AggroRange", 12f);
            Set(config, "CombatIntervalSeconds", 0.25f);
            Set(config, "SpawnProtectionSeconds", 0f);
            Set(config, "StarterItems", new List<string> { "rock" });
            ServerMgr.BeachSpawn = new Vector3(60f, 2f, 60f);
            GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
            ItemManager.ItemFactory = CreateStarterItem;
            BasePlayer.activePlayerList = Array.Empty<BasePlayer>();

            var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
            var player = Activator.CreateInstance(playerType);
            Set(player, "AiPlayerId", "ai:telemetry");
            Set(player, "ServerId", "na-main");
            Set(player, "DeclaredAi", true);
            Set(player, "Status", "online");
            var listType = typeof(List<>).MakeGenericType(playerType);
            var players = (IList)Activator.CreateInstance(listType);
            players.Add(player);
            InvokeResult(agent, "Reconcile", players);

            var avatars = (IDictionary)Get(agent, "avatars");
            var avatar = avatars["ai:telemetry"];
            var attacker = (BasePlayer)Get(avatar, "Entity");
            var weapon = attacker.inventory.containerBelt.items[0].GetHeldEntity() as BaseMelee;
            var victim = new BasePlayer
            {
                userID = 76561198000000007UL,
                displayName = "Raider",
                IsNpc = false,
                IsConnected = true,
                health = 60f,
            };
            victim.transform.position = attacker.transform.position;
            BasePlayer.activePlayerList = new BasePlayer[] { victim };
            var damage = new HitInfo
            {
                Initiator = attacker,
                WeaponPrefab = weapon,
                damageTypes = new DamageTypeList { Value = 25f },
            };
            InvokeResult(agent, "OnEntityTakeDamage", victim, damage);
            InvokePrivate(agent, "CombatAvatars");

            Check("combat telemetry is posted", received.Wait(3000));
            Check("combat telemetry reports damage", body != null && body.Contains("\"damage\":25"));
            Check("combat telemetry reports the killer weapon", body != null && body.Contains("\"weapon\":\"rock\""));
            Check("combat telemetry reports assists", body != null && body.Contains("\"assists\":[]"));
            Check("combat telemetry reports loot loss", body != null && body.Contains("\"loot_items\":0"));
            Check("combat telemetry reports fight duration", body != null && body.Contains("\"fight_duration_seconds\""));
            server.Wait(1000);
            listener.Stop();
            BasePlayer.activePlayerList = Array.Empty<BasePlayer>();
        }
    }

    private static Item CreateStarterItem(string shortname, int amount)
    {
        var item = new Item { amount = amount, shortname = shortname };
        if (shortname == "rock" || shortname == "torch")
        {
            item.HeldEntity = new BaseMelee
            {
                ShortPrefabName = shortname,
                TotalDamage = shortname == "rock" ? 60f : 10f,
            };
        }
        return item;
    }

    private static void AiDeathReported(string root)
    {
        var probe = new TcpListener(IPAddress.Loopback, 0);
        probe.Start();
        var port = ((IPEndPoint)probe.LocalEndpoint).Port;
        probe.Stop();

        using (var listener = new HttpListener())
        {
            listener.Prefixes.Add($"http://127.0.0.1:{port}/");
            listener.Start();
            string body = null;
            string authorization = null;
            var received = new ManualResetEventSlim();
            var server = Task.Run(() =>
            {
                try
                {
                    var context = listener.GetContext();
                    authorization = context.Request.Headers["Authorization"];
                    using (var reader = new StreamReader(context.Request.InputStream, Encoding.UTF8))
                    {
                        body = reader.ReadToEnd();
                    }
                    context.Response.StatusCode = 200;
                    context.Response.Close();
                }
                catch
                {
                    // Listener shutdown is expected after the assertion window.
                }
                finally
                {
                    received.Set();
                }
            });

            var agent = NewAgent(Path.Combine(root, "death.jsonl"), ownerId: 7, allowUnowned: false);
            var config = Get(agent, "config");
            Set(config, "GenesisEventUrl", $"http://127.0.0.1:{port}/v1/event");
            Set(config, "GenesisEventToken", "event-token");
            Set(config, "ReportAiDeaths", true);
            Set(config, "ActionAckTimeoutSeconds", 3);
            Set(config, "SpawnOnBeach", true);
            Set(config, "StarterItems", new List<string> { "rock", "torch" });
            ServerMgr.BeachSpawn = new Vector3(5f, 2f, 5f);
            GameManager.EntityFactory = (prefab, position, rotation) => new BasePlayer { OwnerID = 7 };
            ItemManager.ItemFactory = (shortname, amount) => new Item { amount = amount, shortname = shortname };

            var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
            var player = Activator.CreateInstance(playerType);
            Set(player, "AiPlayerId", "ai:death");
            Set(player, "ServerId", "na-main");
            Set(player, "DeclaredAi", true);
            Set(player, "Status", "online");
            var listType = typeof(List<>).MakeGenericType(playerType);
            var players = (IList)Activator.CreateInstance(listType);
            players.Add(player);
            InvokeResult(agent, "Reconcile", players);

            var avatars = (IDictionary)Get(agent, "avatars");
            var avatar = avatars["ai:death"];
            var entity = (BasePlayer)Get(avatar, "Entity");
            var killer = new BasePlayer { userID = 76561198000000002UL, displayName = "Raider" };
            var info = new HitInfo { InitiatorPlayer = killer };
            InvokeResult(agent, "OnEntityDeath", entity, info);

            Check("AI death report is posted", received.Wait(3000));
            Check("AI death report carries the operator token", authorization == "Bearer event-token");
            Check("AI death report names the AI", body != null && body.Contains("\"kind\":\"ai_died\"") && body.Contains("\"actor\":\"ai:death\""));
            Check("AI death report names the killer", body != null && body.Contains("\"killed_by\":\"human:76561198000000002\""));
            server.Wait(1000);
            listener.Stop();
        }
    }

    private static BuildingBlock NewBlock(ulong ownerId)
    {
        var block = new BuildingBlock { OwnerID = ownerId };
        block.transform.position = new Vector3(0, 0, 0);
        BaseNetworkable.serverEntities = new BaseNetworkable[] { block };
        return block;
    }

    private static object NewAgent(string receiptPath, ulong ownerId, bool allowUnowned)
    {
        var agent = new KobaGenesisAgent();
        var configType = typeof(KobaGenesisAgent).GetNestedType("Configuration", BindingFlags.NonPublic);
        var config = Activator.CreateInstance(configType, nonPublic: true);
        Set(config, "ExecuteAdaptiveActions", true);
        Set(config, "AllowUnownedStructures", allowUnowned);
        Set(config, "ExecutorOwnerId", ownerId);
        Set(config, "MaxActionDistance", 6f);
        Set(config, "ExpansionPrefab", "assets/prefabs/building core/foundation/foundation.prefab");
        Set(config, "RequireSignedCommands", false);
        Set(config, "CommandSigningSecret", "");
        Set(config, "ActionReceiptMaxBytes", 1048576L);
        Set(agent, "config", config);
        Set(agent, "actionReceiptPath", receiptPath);
        InvokePrivate(agent, "LoadActionReceipts");
        return agent;
    }

    private static void AddAvatar(object agent, string aiId, float x, float y, float z)
    {
        var avatarType = typeof(KobaGenesisAgent).GetNestedType("Avatar", BindingFlags.NonPublic);
        var avatar = Activator.CreateInstance(avatarType);
        var entity = new BaseEntity { OwnerID = 7 };
        entity.transform.position = new Vector3(x, y, z);
        Set(avatar, "Entity", entity);
        Set(avatar, "Target", new Vector3(x, y, z));
        var avatars = (IDictionary)Get(agent, "avatars");
        avatars[aiId] = avatar;

        var playerType = typeof(KobaGenesisAgent).GetNestedType("BridgePlayer", BindingFlags.NonPublic);
        var player = Activator.CreateInstance(playerType);
        Set(player, "AiPlayerId", aiId);
        Set(player, "ServerId", "");
        Set(player, "Status", "online");
        Set(player, "DeclaredAi", true);
        Set(player, "BasePosition", new List<float> { x, y, z });
        Set(player, "BaseOwnerId", 7UL);
        var players = (IDictionary)Get(agent, "bridgePlayers");
        players[aiId] = player;
    }

    private static object MakeEvent(
        string kind,
        string commandId,
        string target,
        string aiId,
        int quantity = 1)
    {
        var eventType = typeof(KobaGenesisAgent).GetNestedType("BridgeEvent", BindingFlags.NonPublic);
        var item = Activator.CreateInstance(eventType);
        Set(item, "Kind", kind);
        Set(item, "Visibility", "public");
        Set(item, "ServerId", "");
        Set(item, "Actor", aiId);
        Set(item, "Target", target);
        Set(item, "Tick", 1);
        Set(item, "CommandId", commandId);
        Set(item, "Payload", new Dictionary<string, object>
        {
            ["ai_id"] = aiId,
            ["target"] = target,
            ["target_piece"] = target,
            ["item_shortname"] = target,
            ["quantity"] = quantity,
            ["costs"] = new Dictionary<string, object> { ["wood"] = 100.0 },
            ["declared_ai"] = true,
        });
        return item;
    }

    private static void Invoke(object agent, object item)
    {
        var eventType = typeof(KobaGenesisAgent).GetNestedType("BridgeEvent", BindingFlags.NonPublic);
        var listType = typeof(List<>).MakeGenericType(eventType);
        var list = (IList)Activator.CreateInstance(listType);
        list.Add(item);
        var method = typeof(KobaGenesisAgent).GetMethod("ExecuteAdaptiveActions", BindingFlags.Instance | BindingFlags.NonPublic);
        method.Invoke(agent, new object[] { list });
    }

    private static object InvokeResult(object target, string name, params object[] args)
    {
        var method = target.GetType().GetMethod(name, BindingFlags.Instance | BindingFlags.NonPublic);
        return method.Invoke(target, args);
    }

    private static void InvokePrivate(object target, string name)
    {
        var method = target.GetType().GetMethod(name, BindingFlags.Instance | BindingFlags.NonPublic);
        method.Invoke(target, null);
    }

    private static object Get(object target, string name)
    {
        var field = target.GetType().GetField(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        return field.GetValue(target);
    }

    private static void Set(object target, string name, object value)
    {
        var field = target.GetType().GetField(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        if (field == null) throw new InvalidOperationException("missing field " + name);
        field.SetValue(target, value);
    }

    private static void Check(string description, bool condition)
    {
        if (condition)
        {
            Console.WriteLine("PASS " + description);
            return;
        }
        failures++;
        Console.WriteLine("FAIL " + description);
    }
}
