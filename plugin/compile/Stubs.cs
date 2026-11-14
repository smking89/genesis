// Minimal stand-ins for the Oxide/Rust/Unity types the plugin touches.
//
// Purpose: compile plugin/MonumentWiring.cs so syntax, control flow and our own
// member usage are checked. This does NOT validate the real API surface -- if a
// member here differs from Oxide's or Rust's, this build will still pass. Treat
// a green build as "the C# is well-formed", never as "it runs on a server".

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

namespace Newtonsoft.Json
{
    [AttributeUsage(AttributeTargets.Field | AttributeTargets.Property)]
    public sealed class JsonPropertyAttribute : Attribute
    {
        public JsonPropertyAttribute(string propertyName = null)
        {
            PropertyName = propertyName;
        }

        public string PropertyName { get; }

        public ObjectCreationHandling ObjectCreationHandling { get; set; }
    }

    public enum ObjectCreationHandling
    {
        Auto,
        Reuse,
        Replace,
    }

    public sealed class JsonException : Exception
    {
        public JsonException(string message = "") : base(message)
        {
        }
    }

    public static class JsonConvert
    {
        private static readonly JsonSerializerOptions Options = new JsonSerializerOptions
        {
            IncludeFields = true,
            PropertyNameCaseInsensitive = true,
        };

        public static T DeserializeObject<T>(string value) where T : class
            => JsonSerializer.Deserialize<T>(value, Options);

        public static string SerializeObject(object value)
            => JsonSerializer.Serialize(value, value.GetType(), Options);
    }
}

namespace UnityEngine
{
    public struct Vector3
    {
        public float x;
        public float y;
        public float z;

        public Vector3(float x, float y, float z)
        {
            this.x = x;
            this.y = y;
            this.z = z;
        }

        public static Vector3 zero => default;

        public static Vector3 one => new Vector3(1f, 1f, 1f);

        public static Vector3 up => new Vector3(0f, 1f, 0f);

        public static Vector3 down => new Vector3(0f, -1f, 0f);

        public static Vector3 forward => new Vector3(0f, 0f, 1f);

        public float sqrMagnitude => x * x + y * y + z * z;

        public float magnitude => (float)Math.Sqrt(sqrMagnitude);

        public static Vector3 Cross(Vector3 left, Vector3 right)
            => new Vector3(left.y * right.z - left.z * right.y,
                left.z * right.x - left.x * right.z,
                left.x * right.y - left.y * right.x);

        public Vector3 normalized
        {
            get
            {
                var length = (float)Math.Sqrt(x * x + y * y + z * z);
                return length < 0.0001f ? default : new Vector3(x / length, y / length, z / length);
            }
        }

        public static Vector3 operator +(Vector3 left, Vector3 right)
            => new Vector3(left.x + right.x, left.y + right.y, left.z + right.z);

        public static Vector3 operator -(Vector3 left, Vector3 right)
            => new Vector3(left.x - right.x, left.y - right.y, left.z - right.z);

        public static Vector3 operator *(Vector3 value, float scale)
            => new Vector3(value.x * scale, value.y * scale, value.z * scale);

        public static float Distance(Vector3 a, Vector3 b)
            => (float)Math.Sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z));

        public override string ToString() => $"({x}, {y}, {z})";
    }

    public struct Quaternion
    {
        public static Quaternion identity => default;

        public static Quaternion Euler(float x, float y, float z) => default;

        public static Quaternion LookRotation(Vector3 forward) => default;
    }

    public struct RaycastHit
    {
        public Vector3 point;
    }

    public struct Ray
    {
        public Vector3 origin;
        public Vector3 direction;

        public Ray(Vector3 origin, Vector3 direction)
        {
            this.origin = origin;
            this.direction = direction;
        }
    }

    public static class LayerMask
    {
        public static int GetMask(params string[] layerNames) => -1;
    }

    public static class Physics
    {
        public static bool Raycast(Vector3 origin, Vector3 direction, out RaycastHit hit, float distance)
        {
            hit = default;
            return false;
        }
    }

    public class Rigidbody
    {
        public bool isKinematic;
        public float mass;
        public float drag;
        public Vector3 velocity;

        public void AddForce(Vector3 force, ForceMode mode = ForceMode.Force)
        {
        }
    }

    public enum ForceMode
    {
        Force,
        Acceleration,
        Impulse,
        VelocityChange,
    }

    public class Collider
    {
        public bool enabled;
    }

    public static class Time
    {
        public static float realtimeSinceStartup => 0f;
    }

    public static class TerrainMeta
    {
        public static HeightMap HeightMap { get; } = new HeightMap();
    }

    public class HeightMap
    {
        public float GetHeight(Vector3 position) => 0f;
    }

    public class Transform
    {
        public Vector3 position;
        public Quaternion rotation;
        public Vector3 localScale;
        public Vector3 localPosition;
        public Vector3 forward => new Vector3(0f, 0f, 1f);
    }

    public static class Debug
    {
        public static void LogWarning(string message)
        {
        }
    }

    public static class Mathf
    {
        public static float Max(float a, float b) => a > b ? a : b;

        public static int CeilToInt(float value) => (int)Math.Ceiling(value);

        public static int Clamp(int value, int min, int max)
            => value < min ? min : (value > max ? max : value);

        public static float Clamp(float value, float min, float max)
            => value < min ? min : (value > max ? max : value);
    }

    public enum TextAnchor
    {
        UpperLeft,
        UpperCenter,
        UpperRight,
        MiddleLeft,
        MiddleCenter,
        MiddleRight,
        LowerLeft,
        LowerCenter,
        LowerRight,
    }
}

namespace ProtoBuf
{
    public class PlayerInventory
    {
    }
}

namespace Oxide.Core
{
    namespace Libraries
    {
        public sealed class Timer
        {
            public void Destroy()
            {
            }
        }
    }

    public sealed class DataFileSystem
    {
        public T ReadObject<T>(string name) => default;

        public void WriteObject<T>(string name, T value)
        {
        }
    }

    public sealed class OxideCore
    {
        public string DataDirectory => "/tmp";

        public DataFileSystem DataFileSystem { get; } = new DataFileSystem();
    }

    public static class Interface
    {
        public static OxideCore Oxide { get; } = new OxideCore();
    }
}

namespace Oxide.Plugins
{
    using UnityEngine;

    [AttributeUsage(AttributeTargets.Class)]
    public sealed class InfoAttribute : Attribute
    {
        public InfoAttribute(string title, string author, string version)
        {
        }
    }

    [AttributeUsage(AttributeTargets.Class)]
    public sealed class DescriptionAttribute : Attribute
    {
        public DescriptionAttribute(string text)
        {
        }
    }

    [AttributeUsage(AttributeTargets.Method)]
    public sealed class ChatCommandAttribute : Attribute
    {
        public ChatCommandAttribute(string command)
        {
        }
    }

    [AttributeUsage(AttributeTargets.Method)]
    public sealed class ConsoleCommandAttribute : Attribute
    {
        public ConsoleCommandAttribute(string command)
        {
        }
    }

    public static class ConsoleSystem
    {
        public sealed class Arg
        {
            public string[] Args { get; set; } = Array.Empty<string>();

            public BasePlayer Player() => null;
        }
    }

    public sealed class PluginConfig
    {
        public T ReadObject<T>() where T : class => null;

        public void WriteObject(object value)
        {
        }
    }

    public sealed class Permissions
    {
        public void RegisterPermission(string name, object plugin)
        {
        }

        public bool UserHasPermission(string userId, string name) => true;

        public void GrantUserPermission(string userId, string name, object plugin)
        {
        }

        public void AddUserGroup(string userId, string group)
        {
        }
    }

    public sealed class Plugin
    {
        public object Call(string method, params object[] args) => null;
    }

    public sealed class PluginManager
    {
        public Plugin Find(string name) => null;

        public object Call(string method, params object[] args) => null;

        public object CallHook(string hook, params object[] args) => null;
    }

    public sealed class PluginTimer
    {
        public Oxide.Core.Libraries.Timer Once(float seconds, Action action)
        {
            return new Oxide.Core.Libraries.Timer();
        }

        public Oxide.Core.Libraries.Timer Every(float seconds, Action action)
        {
            return new Oxide.Core.Libraries.Timer();
        }

        public void Destroy()
        {
        }
    }

    public static class Server
    {
        public static void Broadcast(string message)
        {
        }
    }

    public struct NetworkableId
    {
        public ulong Value;

        public object group;

        public NetworkableId ID => this;
    }

    public abstract class BaseNetworkable
    {
        public static IEnumerable<BaseNetworkable> serverEntities { get; set; } = Array.Empty<BaseNetworkable>();

        public string ShortPrefabName { get; set; } = "";

        public NetworkableId net;

        public object NetworkGroup { get; set; }

        public bool enableSaving { get; set; }

        public Transform transform { get; } = new Transform();

        public bool IsDestroyed { get; set; }

        public static Func<BaseNetworkable, Type, object> ComponentFactory;

        public T GetComponent<T>() where T : class => ComponentFactory?.Invoke(this, typeof(T)) as T;

        public T GetComponentInParent<T>() where T : class => null;

        public T[] GetComponentsInChildren<T>() where T : class => Array.Empty<T>();

        public int GetInstanceID() => 0;

        public void SendNetworkUpdateImmediate()
        {
        }

        public virtual void Spawn()
        {
        }

        public void SendNetworkUpdate()
        {
        }

        public void SetParent(BaseNetworkable parent, bool worldPositionStays = false)
        {
        }

        public void Kill()
        {
        }
    }

    public struct OBB
    {
    }

    public class MonumentInfo
    {
        public bool IsSafeZone;
        public bool InBounds;

        public bool IsInBounds(Vector3 position) => InBounds;
    }

    public class TerrainPath
    {
        public List<MonumentInfo> Monuments = new List<MonumentInfo>();
    }

    public static class TerrainMeta
    {
        public static TerrainPath Path { get; } = new TerrainPath();
    }

    public class TriggerSafeZone
    {
        public static List<TriggerSafeZone> allSafeZones = new List<TriggerSafeZone>();
        public static Func<OBB, bool, bool> BoundsCheck;

        public static bool IsBoundsInsideSafeZone(OBB bounds, bool checkCombatZones)
            => BoundsCheck != null && BoundsCheck(bounds, checkCombatZones);
    }

    public class BaseEntity : BaseNetworkable
    {
        public static Func<BaseEntity, Vector3, Vector3, bool> VisibilityCheck;

        public ulong OwnerID { get; set; }

        public bool SafeZone { get; set; }

        public bool InSafeZone() => SafeZone;

        public OBB WorldSpaceBounds() => default;

        public bool IsVisible(Vector3 origin, Vector3 position, float maxDistance)
            => VisibilityCheck == null || VisibilityCheck(this, origin, position);

        public bool IsVisible(Ray ray, int layerMask, float maxDistance)
            => VisibilityCheck == null || VisibilityCheck(this, ray.origin, ray.origin + ray.direction * maxDistance);

        public bool IsVisible(Vector3 position, float maxDistance = float.PositiveInfinity)
            => VisibilityCheck == null || VisibilityCheck(this, position, position);

        [Flags]
        public enum Flags
        {
            None = 0,
            On = 1,
        }

        public void SetFlag(Flags flag, bool value)
        {
        }

        public void SetFlagLocal(Flags flag, bool value)
        {
        }
    }

    public class IOEntity : BaseEntity
    {
        public class IOSlot
        {
            public List<IOEntity> connectedTo { get; } = new List<IOEntity>();
        }

        public IOSlot[] inputs { get; set; } = Array.Empty<IOSlot>();

        public IOSlot[] outputs { get; set; } = Array.Empty<IOSlot>();

        public new void SendNetworkUpdate()
        {
        }
    }

    public class Door : BaseEntity
    {
    }

    public static class BuildingGrade
    {
        public enum Enum
        {
            None,
            Twigs,
            Wood,
            Stone,
            Metal,
            TopTier,
        }
    }

    public class BuildingBlock : BaseCombatEntity
    {
        public BuildingGrade.Enum grade;
        public int UpgradeCount;
        public BuildingGrade.Enum LastGrade;

        public void SetGrade(BuildingGrade.Enum value)
        {
            UpgradeCount += 1;
            LastGrade = value;
            grade = value;
        }

        public void UpdateGrade()
        {
        }
    }

    public class StorageContainer : BaseCombatEntity
    {
        public ItemContainer inventory { get; } = new ItemContainer();
    }

    public class CardReader : IOEntity
    {
    }

    public class Keycard : BaseEntity
    {
    }

    public class DamageTypeList
    {
        public float LastScale { get; private set; } = 1f;
        public float Value { get; set; }

        public float Total() => Value;

        public void ScaleAll(float scale)
        {
            LastScale = scale;
        }
    }

    public class PlayerEyes
    {
        public Vector3 position { get; set; }

        public Quaternion rotation { get; set; }
    }

    public class BaseNavigator
    {
        public Vector3 Destination { get; private set; }

        public bool NavMeshEnabled { get; private set; }

        public int DestinationCalls { get; private set; }

        public bool CanEnableNavMeshNavigation() => true;

        public void SetNavMeshEnabled(bool enabled)
        {
            NavMeshEnabled = enabled;
        }

        public bool SetDestination(Vector3 position, float speedFraction = 1f, float updateInterval = 0.1f, float navmeshSampleDistance = 1f)
        {
            Destination = position;
            DestinationCalls++;
            return true;
        }

        public void StopNavMesh()
        {
            NavMeshEnabled = false;
        }
    }

    public struct HeldEntityServerUseParams
    {
        public float damageModifier;
        public float speedModifier;
        public Vector3? originOverride;
        public bool useBulletThickness;
        public bool useProtectionForNPCs;

        public static HeldEntityServerUseParams Default => new HeldEntityServerUseParams
        {
            damageModifier = 1f,
            speedModifier = 1f,
            useProtectionForNPCs = true,
        };
    }

    public class HeldEntity : BaseEntity
    {
        public virtual void ServerUse(HeldEntityServerUseParams parameters)
        {
        }
    }

    public class AttackEntity : HeldEntity
    {
    }

    public class BaseMelee : AttackEntity
    {
        public float TotalDamage = 10f;
        public int AttackCount { get; private set; }

        public void GetAttackStats(HitInfo info)
        {
        }

        public void DoAttackShared(HitInfo info)
        {
            AttackCount++;
            if (info.HitEntity is BaseCombatEntity victim)
            {
                victim.Hurt(TotalDamage, Rust.DamageType.Blunt, info.Initiator, true);
            }
        }
    }

    public class Magazine
    {
        public int capacity = 30;
        public int contents;
        public ItemDefinition ammoType;
    }

    public class BaseProjectile : AttackEntity
    {
        public bool CanAiAttackValue { get; set; } = true;
        public int ShotsFired { get; private set; }
        public int ReloadCount { get; private set; }
        public Magazine primaryMagazine { get; set; } = new Magazine();

        public bool CanAiAttack() => CanAiAttackValue;

        public ItemDefinition PrimaryMagazineAmmo => null;

        public void ServerReload()
        {
            ReloadCount++;
        }

        public override void ServerUse(HeldEntityServerUseParams parameters)
        {
            ShotsFired++;
        }
    }

    public class HitInfo
    {
        public BasePlayer InitiatorPlayer { get; set; }

        public BaseEntity Initiator { get; set; }

        public BaseEntity WeaponPrefab { get; set; }

        public AttackEntity Weapon { get; set; }

        public BaseEntity HitEntity { get; set; }

        public Vector3 HitPositionWorld { get; set; }

        public Vector3 HitNormalWorld { get; set; }

        public Vector3 PointStart { get; set; }

        public Vector3 PointEnd { get; set; }

        public bool DoHitEffects { get; set; }

        public bool DoDecals { get; set; }

        public bool UseProtection { get; set; }

        public bool UseProtectionForNPCs { get; set; }

        public bool DidHit { get; set; }

        public DamageTypeList damageTypes { get; set; } = new DamageTypeList();
    }

    public class BaseCombatEntity : BaseEntity
    {
        public float health = 100f;

        public void Hurt(float amount, Rust.DamageType type = Rust.DamageType.Generic, BaseEntity attacker = null, bool useProtection = true)
        {
            health -= amount;
            if (health <= 0f && this is BasePlayer player) player.Dead = true;
        }
    }

    public class HackableLockedCrate : BaseCombatEntity
    {
    }

    public class BaseMountable : BaseCombatEntity
    {
        public BaseVehicle VehicleParent() => null;
    }

    public class BaseVehicle : BaseCombatEntity
    {
        public BasePlayer GetDriver() => null;

        public BasePlayer GetMounted() => null;
    }

    public class ScrapTransportHelicopter : BaseVehicle
    {
    }

    public class BasePlayer : BaseCombatEntity
    {
        public static IEnumerable<BasePlayer> activePlayerList { get; set; } = Array.Empty<BasePlayer>();

        public static BasePlayer FindByID(ulong userId)
        {
            foreach (var player in activePlayerList)
            {
                if (player != null && player.userID == userId) return player;
            }
            return null;
        }

        public string UserIDString { get; set; } = "";

        public ulong userID { get; set; }

        public ulong currentTeam { get; set; }

        public bool IsNpc { get; set; }

        public bool IsConnected { get; set; } = true;

        public string displayName { get; set; } = "";

        public PlayerInventory inventory { get; } = new PlayerInventory();

        public PlayerEyes eyes { get; } = new PlayerEyes();

        public Item GetActiveItem()
        {
            foreach (var item in inventory.containerBelt.items)
            {
                if (item != null) return item;
            }
            return null;
        }

        public void UpdateActiveItem(ItemId id)
        {
        }

        public bool BuildingBlocked { get; set; }

        public bool NoRespawnZone { get; set; }

        public bool IsBuildingBlocked() => BuildingBlocked;

        public bool InNoRespawnZone() => NoRespawnZone;

        public void Teleport(Vector3 position)
        {
        }

        public bool Dead { get; set; }

        public bool IsDead() => Dead;

        public class SpawnPoint
        {
            public Vector3 pos;
            public Quaternion rot;
        }
    }

    public static class ServerMgr
    {
        public static Vector3 BeachSpawn = new Vector3(500f, 1f, 500f);

        public static BasePlayer.SpawnPoint FindSpawnPoint(BasePlayer forPlayer = null, ulong teamId = 0)
            => new BasePlayer.SpawnPoint { pos = BeachSpawn, rot = Quaternion.identity };
    }

    public static class SpawnHandler
    {
        public static BasePlayer.SpawnPoint GetSpawnPoint()
            => new BasePlayer.SpawnPoint { pos = ServerMgr.BeachSpawn, rot = Quaternion.identity };
    }

    public class ItemDefinition
    {
        public int itemid;
        public string shortname;
    }

    public class Item
    {
        public ItemId uid;
        public int amount;
        public string shortname;
        public ItemDefinition info;
        public BaseEntity HeldEntity;
        public bool Dropped;
        public Vector3 DropPosition;

        public BaseEntity GetHeldEntity() => HeldEntity;

        public void Drop(Vector3 position, Vector3 velocity)
        {
            Dropped = true;
            DropPosition = position;
        }
    }

    public struct ItemId
    {
        public ulong Value;
    }

    public class ItemContainer
    {
        public List<Item> items { get; } = new List<Item>();
        public List<Item> itemList => items;
        public int capacity = int.MaxValue;

        public void Clear() => items.Clear();

        public bool Insert(Item item)
        {
            if (item == null || items.Count >= capacity) return false;
            items.Add(item);
            return true;
        }

        public bool GiveItem(Item item, ItemContainer container = null)
            => (container ?? this).Insert(item);

        public Item GetSlot(int index)
            => index >= 0 && index < items.Count ? items[index] : null;
    }

    public class PlayerInventory
    {
        public ItemContainer containerBelt { get; } = new ItemContainer();
        public ItemContainer containerMain { get; } = new ItemContainer();

        public int GetAmount(int itemid)
            => containerMain.items.Where(i => i.info != null && i.info.itemid == itemid).Sum(i => i.amount)
               + containerBelt.items.Where(i => i.info != null && i.info.itemid == itemid).Sum(i => i.amount);

        public int Take(ItemContainer container, int itemid, int amount)
        {
            var remaining = Math.Max(0, amount);
            var taken = 0;
            foreach (var item in containerMain.items.Concat(containerBelt.items).ToList())
            {
                if (remaining <= 0) break;
                if (item.info == null || item.info.itemid != itemid) continue;
                var take = Math.Min(item.amount, remaining);
                item.amount -= take;
                taken += take;
                remaining -= take;
                if (item.amount <= 0)
                {
                    containerMain.items.Remove(item);
                    containerBelt.items.Remove(item);
                }
            }
            return taken;
        }

        public bool GiveItem(Item item, ItemContainer container = null)
            => (container ?? containerBelt).Insert(item);

        public ProtoBuf.PlayerInventory Save() => new ProtoBuf.PlayerInventory();

        public void Load(ProtoBuf.PlayerInventory saved)
        {
        }

        public void Strip()
        {
            containerBelt.items.Clear();
        }
    }

    public static class ItemManager
    {
        public static Func<string, int, Item> ItemFactory;

        public static ItemDefinition FindItemDefinition(string shortname) => null;

        public static Item CreateByName(string shortname, int amount = 1)
            => ItemFactory != null ? ItemFactory(shortname, amount) : null;
    }

    public sealed class GameManager
    {
        public static GameManager server { get; } = new GameManager();

        public static Func<string, Vector3, Quaternion, BaseEntity> EntityFactory;

        public BaseEntity CreateEntity(string prefab, Vector3 position, Quaternion rotation)
            => EntityFactory != null ? EntityFactory(prefab, position, rotation) : null;
    }

    public abstract class RustPlugin
    {
        protected PluginConfig Config { get; } = new PluginConfig();

        protected Permissions permission { get; } = new Permissions();

        protected PluginManager plugins { get; } = new PluginManager();

        protected PluginTimer timer { get; } = new PluginTimer();

        protected virtual void LoadDefaultConfig()
        {
        }

        protected virtual void LoadConfig()
        {
        }

        protected virtual void SaveConfig()
        {
        }

        protected void Puts(string format, params object[] args)
        {
        }

        protected void PrintWarning(string format, params object[] args)
        {
        }

        protected void PrintError(string format, params object[] args)
        {
        }

        protected void SendReply(BasePlayer player, string format, params object[] args)
        {
        }
    }
}

namespace Rust
{
    public enum DamageType
    {
        Generic,
        Blunt,
    }

    public class Signage : Oxide.Plugins.BaseEntity
    {
        public string text = "";
        public int fontSize = 14;
    }
}

namespace Oxide.Game.Rust.Cui
{
    using System;
    using System.Collections.Generic;
    using Oxide.Plugins;
    using UnityEngine;

    public interface ICuiComponent
    {
    }

    public class CuiRectTransformComponent : ICuiComponent
    {
        public string AnchorMin { get; set; } = "0 0";
        public string AnchorMax { get; set; } = "1 1";
        public string OffsetMin { get; set; } = "0 0";
        public string OffsetMax { get; set; } = "0 0";
    }

    public class CuiImageComponent : ICuiComponent
    {
        public string Color { get; set; } = "1 1 1 1";
        public string Sprite { get; set; }
        public string Material { get; set; }
    }

    public class CuiTextComponent : ICuiComponent
    {
        public string Text { get; set; } = "";
        public string Font { get; set; } = "robotocondensed-regular.ttf";
        public int FontSize { get; set; } = 14;
        public string Color { get; set; } = "1 1 1 1";
        public TextAnchor Align { get; set; } = TextAnchor.MiddleCenter;
    }

    public class CuiPanel : ICuiComponent
    {
        public CuiImageComponent Image { get; } = new CuiImageComponent();
        public CuiRectTransformComponent RectTransform { get; } = new CuiRectTransformComponent();
        public bool CursorEnabled { get; set; }
        public bool KeyboardEnabled { get; set; }
    }

    public class CuiLabel : ICuiComponent
    {
        public CuiTextComponent Text { get; } = new CuiTextComponent();
        public CuiRectTransformComponent RectTransform { get; } = new CuiRectTransformComponent();
    }

    public class CuiElement
    {
        public string Name { get; set; }
        public string Parent { get; set; } = "Hud";
        public List<ICuiComponent> Components { get; } = new List<ICuiComponent>();
    }

    public class CuiElementContainer : List<CuiElement>
    {
        public string Add(CuiPanel panel, string parent = "Hud", string name = null)
        {
            var elementName = string.IsNullOrEmpty(name) ? Guid.NewGuid().ToString("N") : name;
            Add(new CuiElement
            {
                Name = elementName,
                Parent = parent,
                Components = { panel.Image, panel.RectTransform },
            });
            return elementName;
        }

        public string Add(CuiLabel label, string parent = "Hud", string name = null)
        {
            var elementName = string.IsNullOrEmpty(name) ? Guid.NewGuid().ToString("N") : name;
            Add(new CuiElement
            {
                Name = elementName,
                Parent = parent,
                Components = { label.Text, label.RectTransform },
            });
            return elementName;
        }
    }

    public static class CuiHelper
    {
        public static bool AddUi(BasePlayer player, CuiElementContainer container) => true;

        public static bool DestroyUi(BasePlayer player, string name) => true;
    }
}
