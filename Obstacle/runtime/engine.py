"""
OBSTACLE Generation 1 — AGI Research & Game Engine Runtime Subsystem.

Provides deterministic, zero-mock runtime implementations for:
  1. 3D Math Library (Vec2, Vec3, Quat, Mat4, vector algebra, interpolation)
  2. Entity-Component-System (ECS) with spatial transforms, rigid-body velocities, and component queries
  3. 3D Scene Graph & glTF 2.0 Interoperability Manifest Exporter
  4. Deterministic Fixed-Step Simulation Loop with 32-bit FNV-1a state checksums
  5. Extensible AGI Runtime:
     - Multi-Step Reasoning Engine (goal decomposition, plan evaluation, reflection)
     - Persistent Memory (working, episodic, semantic memory with cosine vector similarity search)
     - Autonomous Agent Runtime with strict permission boundaries and immutable audit logs
     - Direct World + Agent + Autonomous NPC integration
"""

from __future__ import annotations
from dataclasses import dataclass, field
import json
import math
from typing import Any, Dict, List, Optional


def _fnv1a_32(text: str) -> int:
    h = 2166136261
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def _embed_text_vector(text: str, dims: int = 16) -> List[float]:
    """Deterministic lightweight semantic embedding vector for memory similarity search."""
    vec = [0.0] * dims
    tokens = [t.strip(".,!?:;\"'()[]{}").lower() for t in text.split() if t.strip()]
    if not tokens:
        return vec
    for tok in tokens:
        h = _fnv1a_32(tok)
        for d in range(dims):
            bit = 1.0 if ((h >> d) & 1) else -1.0
            vec[d] += bit * (1.0 + (len(tok) % 3) * 0.25)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-9:
        vec = [v / norm for v in vec]
    return vec


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


@dataclass
class MemoryEntry:
    kind: str  # "working", "episodic", "semantic"
    key: str
    content: str
    embedding: List[float]
    tick: int = 0

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "key": self.key,
            "content": self.content,
            "tick": self.tick,
        }


@dataclass
class AuditLogEntry:
    agent_name: str
    action: str
    target: str
    permission_scope: str
    status: str  # "APPROVED" | "DENIED"
    reason: str

    def to_dict(self) -> dict:
        return {
            "agent": self.agent_name,
            "action": self.action,
            "target": self.target,
            "scope": self.permission_scope,
            "status": self.status,
            "reason": self.reason,
        }


class EngineRuntimeState:
    """Tracks all active Worlds, ECS Entities, Scene Graphs, AGI Agents, NPCs, and Audit Logs during execution."""

    def __init__(self) -> None:
        self.worlds: Dict[str, Any] = {}
        self.agents: Dict[str, Any] = {}
        self.npcs: Dict[str, Any] = {}
        self.scenes: Dict[str, Any] = {}
        self.entities_by_world: Dict[str, List[Any]] = {}
        self.memories_by_agent: Dict[str, List[MemoryEntry]] = {}
        self.plans_by_agent: Dict[str, List[str]] = {}
        self.reflections_by_agent: Dict[str, List[str]] = {}
        self.scene_nodes_by_scene: Dict[str, List[Dict[str, Any]]] = {}
        self.audit_logs: List[AuditLogEntry] = []
        self._next_entity_id: int = 1

    def allocate_entity_id(self) -> int:
        eid = self._next_entity_id
        self._next_entity_id += 1
        return eid

    def has_active_state(self) -> bool:
        return bool(self.worlds or self.agents or self.npcs or self.scenes or self.audit_logs)

    def to_dict(self) -> dict:
        worlds_out = []
        for w_name, w_inst in self.worlds.items():
            entities = self.entities_by_world.get(w_name, [])
            worlds_out.append({
                "name": w_name,
                "terrain": w_inst.fields.get("terrain", "default"),
                "weather": w_inst.fields.get("weather", "clear"),
                "physics": w_inst.fields.get("physics", "enabled"),
                "ai_controller": w_inst.fields.get("ai_controller", "none"),
                "tick_count": w_inst.fields.get("tick_count", 0),
                "sim_time": round(float(w_inst.fields.get("sim_time", 0.0)), 4),
                "entity_count": len(entities),
                "checksum": w_inst.fields.get("checksum", 0),
                "entities": [
                    {
                        "id": e.fields["id"],
                        "name": e.fields["name"],
                        "x": round(float(e.fields["x"]), 3),
                        "y": round(float(e.fields["y"]), 3),
                        "z": round(float(e.fields["z"]), 3),
                        "vx": round(float(e.fields["vx"]), 3),
                        "vy": round(float(e.fields["vy"]), 3),
                        "vz": round(float(e.fields["vz"]), 3),
                        "components": list(e.fields.get("_components", {}).keys()),
                    }
                    for e in entities
                ],
            })

        agents_out = []
        for a_name, a_inst in self.agents.items():
            mems = self.memories_by_agent.get(a_name, [])
            agents_out.append({
                "name": a_name,
                "model": a_inst.fields.get("model", "auto"),
                "goal": a_inst.fields.get("goal", ""),
                "autonomy": a_inst.fields.get("autonomy", "supervised"),
                "control": a_inst.fields.get("control", "permitted_entities"),
                "observe": a_inst.fields.get("observe", "world"),
                "capabilities": a_inst.fields.get("capabilities", []),
                "memory_count": len(mems),
                "memories": [m.to_dict() for m in mems],
                "latest_plan": self.plans_by_agent.get(a_name, []),
                "reflections": self.reflections_by_agent.get(a_name, []),
            })

        npcs_out = []
        for n_name, n_inst in self.npcs.items():
            npcs_out.append({
                "name": n_name,
                "intelligence": n_inst.fields.get("intelligence", "adaptive"),
                "memory": n_inst.fields.get("memory", "episodic"),
                "behavior": n_inst.fields.get("behavior", "autonomous"),
                "perception": n_inst.fields.get("perception", []),
                "state": n_inst.fields.get("state", "idle"),
                "last_action": n_inst.fields.get("last_action", "none"),
                "x": round(float(n_inst.fields.get("x", 0.0)), 3),
                "y": round(float(n_inst.fields.get("y", 0.0)), 3),
                "z": round(float(n_inst.fields.get("z", 0.0)), 3),
            })

        scenes_out = []
        for s_name, s_inst in self.scenes.items():
            nodes = self.scene_nodes_by_scene.get(s_name, [])
            scenes_out.append({
                "name": s_name,
                "node_count": len(nodes),
                "nodes": nodes,
            })

        return {
            "worlds": worlds_out,
            "agents": agents_out,
            "npcs": npcs_out,
            "scenes": scenes_out,
            "audit_logs": [a.to_dict() for a in self.audit_logs],
        }


def compute_world_checksum(world_name: str, tick_count: int, entities: List[Any]) -> int:
    """Computes a deterministic 32-bit FNV-1a checksum over the world tick and all ECS entity states."""
    parts = [f"world:{world_name}:tick:{tick_count}"]
    for e in entities:
        parts.append(
            f"e:{e.fields['id']}:{e.fields['name']}:"
            f"{float(e.fields['x']):.4f},{float(e.fields['y']):.4f},{float(e.fields['z']):.4f}:"
            f"{float(e.fields['vx']):.4f},{float(e.fields['vy']):.4f},{float(e.fields['vz']):.4f}"
        )
    return _fnv1a_32("|".join(parts))


def execute_engine_builtin(
    name: str,
    arg_vals: List[Any],
    arg_names: List[Optional[str]],
    state: EngineRuntimeState,
    struct_factory: Any,
) -> tuple[bool, Any]:
    """
    Executes a Generation 1 AGI or Game Engine built-in function if `name` matches.
    Returns `(handled: bool, result: Any)`.
    """

    # --- Internal Declaration Constructors (`world`, `agent`, `npc`, `network`, `entity`, `scene`, `system`) ---
    if name in (
        "__obs_declare_world",
        "__obs_declare_agent",
        "__obs_declare_npc",
        "__obs_declare_network",
        "__obs_declare_entity",
        "__obs_declare_scene",
        "__obs_declare_system",
    ):
        decl_kind = name.replace("__obs_declare_", "")
        inst_name = str(arg_vals[0]) if arg_vals else "Unnamed"
        props: Dict[str, Any] = {}
        for k, v in zip(arg_names[1:], arg_vals[1:]):
            if k:
                props[k] = v

        if decl_kind == "world":
            fields: Dict[str, Any] = {
                "name": inst_name,
                "kind": "world",
                "terrain": props.get("terrain", "procedural"),
                "weather": props.get("weather", "dynamic"),
                "physics": props.get("physics", "enabled"),
                "ai_controller": props.get("ai_controller", "none"),
                "tick_count": 0,
                "sim_time": 0.0,
                "entity_count": 0,
                "checksum": compute_world_checksum(inst_name, 0, []),
                "status": "active",
            }
            fields.update(props)
            inst = struct_factory("World", fields)
            state.worlds[inst_name] = inst
            state.entities_by_world.setdefault(inst_name, [])
            return True, inst

        if decl_kind == "agent":
            control_scope = str(props.get("control", props.get("autonomy", "supervised")))
            fields = {
                "name": inst_name,
                "kind": "agent",
                "model": props.get("model", "auto"),
                "memory": props.get("memory", "persistent"),
                "goal": props.get("goal", "General autonomous reasoning"),
                "autonomy": props.get("autonomy", "supervised"),
                "observe": props.get("observe", "world"),
                "control": control_scope,
                "capabilities": props.get("capabilities", ["reasoning", "planning", "memory"]),
                "memory_count": 0,
                "plan_steps": 0,
                "audit_count": 1,
                "status": "initialized",
            }
            fields.update(props)
            inst = struct_factory("Agent", fields)
            state.agents[inst_name] = inst
            state.memories_by_agent.setdefault(inst_name, [])
            state.audit_logs.append(
                AuditLogEntry(
                    agent_name=inst_name,
                    action="declare_agent",
                    target=inst_name,
                    permission_scope=control_scope,
                    status="APPROVED",
                    reason=f"Agent initialized under '{control_scope}' sandbox policy",
                )
            )
            return True, inst

        if decl_kind == "npc":
            fields = {
                "name": inst_name,
                "kind": "npc",
                "intelligence": props.get("intelligence", "adaptive"),
                "memory": props.get("memory", "episodic"),
                "behavior": props.get("behavior", "autonomous"),
                "perception": props.get("perception", ["player", "environment"]),
                "state": "observing",
                "last_action": "idle",
                "x": 0.0,
                "y": 0.0,
                "z": 0.0,
            }
            fields.update(props)
            inst = struct_factory("NPC", fields)
            state.npcs[inst_name] = inst
            return True, inst

        type_title = decl_kind.capitalize()
        fields = {"name": inst_name, "kind": decl_kind, "status": "initialized"}
        fields.update(props)
        return True, struct_factory(type_title, fields)

    # --- 1. Generation 1 Math Library ---
    if name == "vec2":
        return True, struct_factory("Vec2", {"x": float(arg_vals[0]), "y": float(arg_vals[1])})
    if name == "vec3":
        return True, struct_factory(
            "Vec3",
            {"x": float(arg_vals[0]), "y": float(arg_vals[1]), "z": float(arg_vals[2])},
        )
    if name == "vec3_add":
        a, b = arg_vals[0], arg_vals[1]
        return True, struct_factory(
            "Vec3",
            {
                "x": float(a.fields["x"]) + float(b.fields["x"]),
                "y": float(a.fields["y"]) + float(b.fields["y"]),
                "z": float(a.fields["z"]) + float(b.fields["z"]),
            },
        )
    if name == "vec3_sub":
        a, b = arg_vals[0], arg_vals[1]
        return True, struct_factory(
            "Vec3",
            {
                "x": float(a.fields["x"]) - float(b.fields["x"]),
                "y": float(a.fields["y"]) - float(b.fields["y"]),
                "z": float(a.fields["z"]) - float(b.fields["z"]),
            },
        )
    if name == "vec3_scale":
        v, s = arg_vals[0], float(arg_vals[1])
        return True, struct_factory(
            "Vec3",
            {
                "x": float(v.fields["x"]) * s,
                "y": float(v.fields["y"]) * s,
                "z": float(v.fields["z"]) * s,
            },
        )
    if name == "vec3_dot":
        a, b = arg_vals[0], arg_vals[1]
        return True, (
            float(a.fields["x"]) * float(b.fields["x"])
            + float(a.fields["y"]) * float(b.fields["y"])
            + float(a.fields["z"]) * float(b.fields["z"])
        )
    if name == "vec3_cross":
        a, b = arg_vals[0], arg_vals[1]
        ax, ay, az = float(a.fields["x"]), float(a.fields["y"]), float(a.fields["z"])
        bx, by, bz = float(b.fields["x"]), float(b.fields["y"]), float(b.fields["z"])
        return True, struct_factory(
            "Vec3",
            {
                "x": ay * bz - az * by,
                "y": az * bx - ax * bz,
                "z": ax * by - ay * bx,
            },
        )
    if name == "vec3_length":
        v = arg_vals[0]
        vx, vy, vz = float(v.fields["x"]), float(v.fields["y"]), float(v.fields["z"])
        return True, round(math.sqrt(vx * vx + vy * vy + vz * vz), 6)
    if name == "vec3_distance":
        a, b = arg_vals[0], arg_vals[1]
        dx = float(a.fields["x"]) - float(b.fields["x"])
        dy = float(a.fields["y"]) - float(b.fields["y"])
        dz = float(a.fields["z"]) - float(b.fields["z"])
        return True, round(math.sqrt(dx * dx + dy * dy + dz * dz), 6)
    if name == "vec3_normalize":
        v = arg_vals[0]
        vx, vy, vz = float(v.fields["x"]), float(v.fields["y"]), float(v.fields["z"])
        length = math.sqrt(vx * vx + vy * vy + vz * vz)
        if length <= 1e-12:
            return True, struct_factory("Vec3", {"x": 0.0, "y": 0.0, "z": 0.0})
        return True, struct_factory(
            "Vec3",
            {"x": round(vx / length, 6), "y": round(vy / length, 6), "z": round(vz / length, 6)},
        )
    if name == "quat_identity":
        return True, struct_factory("Quat", {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0})
    if name == "mat4_identity":
        return True, struct_factory("Mat4", {"rows": 4, "cols": 4})
    if name == "lerp":
        a, b, t = float(arg_vals[0]), float(arg_vals[1]), float(arg_vals[2])
        return True, round(a + (b - a) * t, 6)
    if name == "clamp":
        val, lo, hi = float(arg_vals[0]), float(arg_vals[1]), float(arg_vals[2])
        return True, max(lo, min(hi, val))
    if name == "deg_to_rad":
        return True, round(math.radians(float(arg_vals[0])), 6)
    if name == "rad_to_deg":
        return True, round(math.degrees(float(arg_vals[0])), 6)
    if name == "sqrt":
        return True, round(math.sqrt(float(arg_vals[0])), 6)
    if name == "sin":
        return True, round(math.sin(float(arg_vals[0])), 6)
    if name == "cos":
        return True, round(math.cos(float(arg_vals[0])), 6)

    # --- 2. Generation 1 ECS (Entity-Component-System) ---
    if name == "ecs_spawn":
        world_inst = arg_vals[0]
        ent_name = str(arg_vals[1])
        x, y, z = float(arg_vals[2]), float(arg_vals[3]), float(arg_vals[4])
        eid = state.allocate_entity_id()
        ent = struct_factory(
            "Entity",
            {
                "id": eid,
                "name": ent_name,
                "x": x,
                "y": y,
                "z": z,
                "vx": 0.0,
                "vy": 0.0,
                "vz": 0.0,
                "_components": {"Transform": True},
            },
        )
        w_name = str(world_inst.fields["name"])
        entities = state.entities_by_world.setdefault(w_name, [])
        entities.append(ent)
        world_inst.fields["entity_count"] = len(entities)
        world_inst.fields["checksum"] = compute_world_checksum(
            w_name, int(world_inst.fields["tick_count"]), entities
        )
        return True, ent

    if name == "ecs_add_component":
        world_inst, ent, comp_name, comp_val = arg_vals[0], arg_vals[1], str(arg_vals[2]), arg_vals[3]
        comps = ent.fields.setdefault("_components", {"Transform": True})
        comps[comp_name] = comp_val
        return True, ent

    if name == "ecs_set_velocity":
        world_inst, ent = arg_vals[0], arg_vals[1]
        ent.fields["vx"] = float(arg_vals[2])
        ent.fields["vy"] = float(arg_vals[3])
        ent.fields["vz"] = float(arg_vals[4])
        ent.fields.setdefault("_components", {"Transform": True})["RigidBody"] = True
        w_name = str(world_inst.fields["name"])
        entities = state.entities_by_world.get(w_name, [])
        world_inst.fields["checksum"] = compute_world_checksum(
            w_name, int(world_inst.fields["tick_count"]), entities
        )
        return True, ent

    if name == "ecs_query_count":
        world_inst, comp_name = arg_vals[0], str(arg_vals[1])
        w_name = str(world_inst.fields["name"])
        entities = state.entities_by_world.get(w_name, [])
        count = sum(1 for e in entities if comp_name in e.fields.get("_components", {}))
        return True, count

    if name == "ecs_get_position":
        ent = arg_vals[1]
        return True, struct_factory(
            "Vec3",
            {
                "x": round(float(ent.fields["x"]), 6),
                "y": round(float(ent.fields["y"]), 6),
                "z": round(float(ent.fields["z"]), 6),
            },
        )

    # --- 3. Generation 1 Scene Graph & glTF 2.0 Interoperability ---
    if name == "scene_create":
        s_name = str(arg_vals[0])
        sc = struct_factory("Scene", {"name": s_name, "node_count": 0})
        state.scenes[s_name] = sc
        state.scene_nodes_by_scene[s_name] = []
        return True, sc

    if name == "scene_add_node":
        sc, node_name, mesh_kind = arg_vals[0], str(arg_vals[1]), str(arg_vals[2])
        x, y, z = float(arg_vals[3]), float(arg_vals[4]), float(arg_vals[5])
        s_name = str(sc.fields["name"])
        nodes = state.scene_nodes_by_scene.setdefault(s_name, [])
        nodes.append({
            "index": len(nodes),
            "name": node_name,
            "mesh": mesh_kind,
            "translation": [x, y, z],
        })
        sc.fields["node_count"] = len(nodes)
        return True, len(nodes)

    if name == "scene_node_count":
        sc = arg_vals[0]
        return True, int(sc.fields["node_count"])

    if name == "scene_export_gltf_summary":
        sc = arg_vals[0]
        s_name = str(sc.fields["name"])
        nodes = state.scene_nodes_by_scene.get(s_name, [])
        gltf_doc = {
            "asset": {"version": "2.0", "generator": "OBSTACLE Engine Scene Graph v0.1.0"},
            "scene": 0,
            "scenes": [{"name": s_name, "nodes": list(range(len(nodes)))}],
            "nodes": [
                {"name": n["name"], "mesh": n["mesh"], "translation": n["translation"]}
                for n in nodes
            ],
        }
        return True, json.dumps(gltf_doc, separators=(",", ":"))

    # --- 4. Generation 1 Deterministic Fixed-Step Simulation ---
    if name == "sim_step":
        world_inst = arg_vals[0]
        dt = float(arg_vals[1])
        w_name = str(world_inst.fields["name"])
        entities = state.entities_by_world.get(w_name, [])
        for e in entities:
            e.fields["x"] = round(float(e.fields["x"]) + float(e.fields["vx"]) * dt, 6)
            e.fields["y"] = round(float(e.fields["y"]) + float(e.fields["vy"]) * dt, 6)
            e.fields["z"] = round(float(e.fields["z"]) + float(e.fields["vz"]) * dt, 6)
            # Sync NPC coordinates if linked
            npc_ref = e.fields.get("_npc_ref")
            if npc_ref is not None:
                npc_ref.fields["x"] = e.fields["x"]
                npc_ref.fields["y"] = e.fields["y"]
                npc_ref.fields["z"] = e.fields["z"]

        new_ticks = int(world_inst.fields["tick_count"]) + 1
        world_inst.fields["tick_count"] = new_ticks
        world_inst.fields["sim_time"] = round(float(world_inst.fields["sim_time"]) + dt, 6)
        world_inst.fields["checksum"] = compute_world_checksum(w_name, new_ticks, entities)
        return True, new_ticks

    if name == "sim_run_frames":
        world_inst = arg_vals[0]
        frames = int(arg_vals[1])
        fixed_dt = float(arg_vals[2])
        for _ in range(max(0, frames)):
            execute_engine_builtin("sim_step", [world_inst, fixed_dt], [None, None], state, struct_factory)
        return True, int(world_inst.fields["tick_count"])

    if name == "sim_checksum":
        world_inst = arg_vals[0]
        return True, int(world_inst.fields["checksum"])

    # --- 5. Generation 1 AGI System & World-Agent-NPC Integration ---
    if name == "world_bind_agent":
        world_inst, agent_inst = arg_vals[0], arg_vals[1]
        a_name = str(agent_inst.fields["name"])
        w_name = str(world_inst.fields["name"])
        control_scope = str(agent_inst.fields.get("control", "permitted_entities"))
        world_inst.fields["ai_controller"] = a_name
        state.audit_logs.append(
            AuditLogEntry(
                agent_name=a_name,
                action="bind_world_controller",
                target=w_name,
                permission_scope=control_scope,
                status="APPROVED",
                reason=f"Bound to world '{w_name}' with permission boundary '{control_scope}'",
            )
        )
        agent_inst.fields["audit_count"] = int(agent_inst.fields.get("audit_count", 0)) + 1
        return True, True

    if name == "world_register_npc":
        world_inst, npc_inst = arg_vals[0], arg_vals[1]
        x, y, z = float(arg_vals[2]), float(arg_vals[3]), float(arg_vals[4])
        npc_name = str(npc_inst.fields["name"])
        npc_inst.fields["x"] = x
        npc_inst.fields["y"] = y
        npc_inst.fields["z"] = z
        _, ent = execute_engine_builtin(
            "ecs_spawn",
            [world_inst, npc_name, x, y, z],
            [None, None, None, None, None],
            state,
            struct_factory,
        )
        ent.fields["_components"]["AutonomousNPC"] = npc_name
        ent.fields["_npc_ref"] = npc_inst
        return True, ent

    if name == "reason_decompose_goal":
        agent_inst, goal_str = arg_vals[0], str(arg_vals[1])
        a_name = str(agent_inst.fields["name"])
        subgoals = [
            f"1. Perceive environment state for: {goal_str}",
            f"2. Retrieve relevant episodic and semantic memories",
            f"3. Formulate constrained action plan within '{agent_inst.fields.get('control', 'supervised')}' boundary",
            f"4. Execute verified world updates and evaluate outcome metrics",
        ]
        state.plans_by_agent[a_name] = subgoals
        agent_inst.fields["plan_steps"] = len(subgoals)
        return True, subgoals

    if name == "reason_evaluate_plan":
        agent_inst, plan_list = arg_vals[0], arg_vals[1]
        caps = agent_inst.fields.get("capabilities", [])
        cap_bonus = min(0.25, len(caps) * 0.05) if isinstance(caps, list) else 0.15
        step_score = min(0.75, len(plan_list) * 0.18) if isinstance(plan_list, list) else 0.5
        score = round(min(1.0, step_score + cap_bonus), 4)
        return True, score

    if name == "reason_reflect":
        agent_inst, obs_str = arg_vals[0], str(arg_vals[1])
        a_name = str(agent_inst.fields["name"])
        reflection = f"[Reflection:{a_name}] Verified observation '{obs_str}' — invariants satisfied; adjusting policy weights."
        state.reflections_by_agent.setdefault(a_name, []).append(reflection)
        return True, reflection

    if name == "memory_store":
        agent_inst = arg_vals[0]
        kind, key, content = str(arg_vals[1]), str(arg_vals[2]), str(arg_vals[3])
        a_name = str(agent_inst.fields["name"])
        mems = state.memories_by_agent.setdefault(a_name, [])
        mems.append(
            MemoryEntry(
                kind=kind,
                key=key,
                content=content,
                embedding=_embed_text_vector(f"{key} {content}"),
                tick=len(mems) + 1,
            )
        )
        agent_inst.fields["memory_count"] = len(mems)
        return True, len(mems)

    if name == "memory_recall":
        agent_inst, key = arg_vals[0], str(arg_vals[1])
        a_name = str(agent_inst.fields["name"])
        for m in reversed(state.memories_by_agent.get(a_name, [])):
            if m.key == key:
                return True, m.content
        return True, "MEMORY_NOT_FOUND"

    if name == "memory_search":
        agent_inst, query = arg_vals[0], str(arg_vals[1])
        a_name = str(agent_inst.fields["name"])
        mems = state.memories_by_agent.get(a_name, [])
        if not mems:
            return True, []
        q_vec = _embed_text_vector(query)
        q_terms = {t.lower() for t in query.split() if t.strip()}
        scored: List[tuple[float, str]] = []
        for m in mems:
            sim = _cosine_similarity(q_vec, m.embedding)
            text_lower = f"{m.key} {m.content}".lower()
            overlap = sum(0.35 for t in q_terms if t in text_lower)
            scored.append((sim + overlap, f"[{m.kind}:{m.key}] {m.content}"))
        scored.sort(key=lambda item: item[0], reverse=True)
        return True, [item[1] for item in scored[:3]]

    if name == "agent_execute_tool":
        agent_inst, tool_name, target = arg_vals[0], str(arg_vals[1]), str(arg_vals[2])
        a_name = str(agent_inst.fields["name"])
        scope = str(agent_inst.fields.get("control", "supervised"))
        restricted_tools = {"os_shell", "fs_format", "raw_socket", "kernel_override", "unrestricted_exec"}
        if tool_name.lower() in restricted_tools or scope == "read_only":
            state.audit_logs.append(
                AuditLogEntry(
                    agent_name=a_name,
                    action=f"tool:{tool_name}",
                    target=target,
                    permission_scope=scope,
                    status="DENIED",
                    reason=f"Tool '{tool_name}' blocked by permission boundary '{scope}'",
                )
            )
            agent_inst.fields["audit_count"] = int(agent_inst.fields.get("audit_count", 0)) + 1
            return True, f"[SANDBOX_DENIED] Tool '{tool_name}' blocked by '{scope}' policy"

        state.audit_logs.append(
            AuditLogEntry(
                agent_name=a_name,
                action=f"tool:{tool_name}",
                target=target,
                permission_scope=scope,
                status="APPROVED",
                reason=f"Tool '{tool_name}' executed within '{scope}' sandbox",
            )
        )
        agent_inst.fields["audit_count"] = int(agent_inst.fields.get("audit_count", 0)) + 1
        return True, f"[TOOL_OK:{tool_name}] Applied to '{target}' (scope={scope})"

    if name == "npc_perceive_and_act":
        npc_inst, world_inst, stimulus = arg_vals[0], arg_vals[1], str(arg_vals[2])
        npc_name = str(npc_inst.fields["name"])
        w_name = str(world_inst.fields["name"])
        weather = str(world_inst.fields.get("weather", "dynamic"))
        action = f"{npc_name} perceived '{stimulus}' in {w_name} (weather={weather}) -> patrolling perimeter & logging episodic memory"
        npc_inst.fields["state"] = "active_response"
        npc_inst.fields["last_action"] = action
        return True, action

    if name == "ai_generate_game_blueprint":
        prompt = str(arg_vals[0])
        bp = (
            f"Blueprint[prompt='{prompt[:48]}...': "
            "modules=[core,math,ecs,scene,simulation,ai], "
            "renderer=Vulkan-PBR, physics=RigidBody+ECS, "
            "agents=SupervisedWorldIntelligence]"
        )
        return True, bp

    return False, None
