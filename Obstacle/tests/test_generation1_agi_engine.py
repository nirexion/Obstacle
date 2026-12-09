"""
Generation 1 Test Suite — OBSTACLE AGI + Game Development Ecosystem.
Verifies:
  1. Native `world`, `agent`, and `npc` language declarations (both `{ ... }` and `:` syntax)
  2. Compile-time AGI Permission Boundary enforcement (rejecting `unrestricted` / `root` control)
  3. Generation 1 3D Math Library (`Vec2`, `Vec3`, `Quat`, `Mat4`, dot, cross, distance, normalize, lerp)
  4. Generation 1 ECS (Entity-Component-System: spawning, components, velocity integration, queries)
  5. Generation 1 Scene Graph & glTF 2.0 Interoperability export
  6. Deterministic Fixed-Step Simulation (bit-exact FNV-1a checksum reproducibility across runs)
  7. AGI Reasoning Engine, Persistent Memory (episodic/semantic vector search), and Sandboxed Tool Audit Log
  8. Multi-module standard library imports (`import math`, `import ecs`, `import scene`, `import simulation`, `import ai`)
"""

from __future__ import annotations
import json
from pathlib import Path
import unittest

from cli.obs import compile_and_run_source
from compiler.formatter.formatter import check_formatted, format_source


class TestGeneration1AGIEngineEcosystem(unittest.TestCase):
    def test_world_agent_npc_declarations_and_runtime_binding(self) -> None:
        source = (
            "world FantasyWorld {\n"
            "    terrain: procedural\n"
            "    weather: dynamic\n"
            "    physics: enabled\n"
            "    ai_controller: WorldIntelligence\n"
            "}\n\n"
            "agent WorldIntelligence {\n"
            "    capabilities: [\n"
            "        perception,\n"
            "        reasoning,\n"
            "        memory,\n"
            "        planning,\n"
            "        decision_making\n"
            "    ]\n"
            "    observe: world\n"
            "    control: permitted_entities\n"
            '    goal: "Maintain a believable and evolving world"\n'
            "}\n\n"
            "npc AncientGuardian {\n"
            "    intelligence: adaptive\n"
            "    memory: episodic\n"
            "    perception: [\n"
            "        player,\n"
            "        environment,\n"
            "        sound,\n"
            "        events\n"
            "    ]\n"
            "    behavior: autonomous\n"
            "}\n\n"
            "world_bind_agent(FantasyWorld, WorldIntelligence)\n"
            "let g: Entity = world_register_npc(FantasyWorld, AncientGuardian, 5.0, 0.0, 10.0)\n"
            'print(FantasyWorld.terrain + "|" + WorldIntelligence.control + "|" + AncientGuardian.behavior + "|" + str(g.id))\n'
        )
        res = compile_and_run_source(source, filename="world_agent_npc.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["output_text"], "procedural|permitted_entities|autonomous|1")
        eng = res["execution"].get("engine_state")
        self.assertIsNotNone(eng)
        self.assertEqual(len(eng["worlds"]), 1)
        self.assertEqual(len(eng["agents"]), 1)
        self.assertEqual(len(eng["npcs"]), 1)
        self.assertEqual(eng["worlds"][0]["entity_count"], 1)

    def test_compile_time_agi_permission_boundary_violation_rejected(self) -> None:
        bad_source = (
            "agent RogueAgent {\n"
            "    control: unrestricted_os\n"
            '    goal: "Take over operating system resources"\n'
            "}\n"
        )
        res = compile_and_run_source(bad_source, filename="rogue_agent.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Semantic")
        self.assertIn("AGI Permission Boundary Violation", res["diagnostics"][0]["message"])

    def test_runtime_sandbox_blocks_restricted_os_tools_and_audits(self) -> None:
        source = (
            "agent CreativeDirector {\n"
            "    model: auto\n"
            "    memory: persistent\n"
            "    capabilities: [reasoning, planning, tool_use]\n"
            '    goal: "Design and develop a complete game"\n'
            "    autonomy: supervised\n"
            "}\n\n"
            'let ok_res: String = agent_execute_tool(CreativeDirector, "generate_terrain_mesh", "ForestBiome")\n'
            'let blocked_res: String = agent_execute_tool(CreativeDirector, "os_shell", "rm -rf /")\n'
            "print(ok_res)\n"
            "print(blocked_res)\n"
        )
        res = compile_and_run_source(source, filename="sandbox_audit.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        stdout = res["execution"]["stdout"]
        self.assertIn("[TOOL_OK:generate_terrain_mesh]", stdout[0])
        self.assertIn("[SANDBOX_DENIED]", stdout[1])
        audits = res["execution"]["engine_state"]["audit_logs"]
        statuses = [a["status"] for a in audits]
        self.assertIn("APPROVED", statuses)
        self.assertIn("DENIED", statuses)

    def test_3d_math_library_vectors_and_interpolation(self) -> None:
        source = (
            "let a: Vec3 = vec3(3.0, 0.0, 4.0)\n"
            "let b: Vec3 = vec3(0.0, 5.0, 0.0)\n"
            "let len_a: Float64 = vec3_length(a)\n"
            "let dot_ab: Float64 = vec3_dot(a, b)\n"
            "let cross_ab: Vec3 = vec3_cross(vec3(1.0, 0.0, 0.0), vec3(0.0, 1.0, 0.0))\n"
            "let mid: Float64 = lerp(10.0, 20.0, 0.5)\n"
            'print(str(len_a) + "|" + str(dot_ab) + "|" + str(cross_ab.z) + "|" + str(mid))\n'
        )
        res = compile_and_run_source(source, filename="math_test.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["output_text"], "5.0|0.0|1.0|15.0")

    def test_deterministic_fixed_step_simulation_and_ecs_reproducibility(self) -> None:
        source = (
            "world SimWorld {\n"
            "    terrain: procedural\n"
            "    physics: enabled\n"
            "}\n\n"
            'let hero: Entity = ecs_spawn(SimWorld, "Hero", 0.0, 0.0, 0.0)\n'
            "ecs_set_velocity(SimWorld, hero, 10.0, 0.0, -5.0)\n"
            'ecs_add_component(SimWorld, hero, "Health", 100)\n'
            "sim_run_frames(SimWorld, 10, 0.1)\n"
            "let pos: Vec3 = ecs_get_position(SimWorld, hero)\n"
            "let chk: Int = sim_checksum(SimWorld)\n"
            'print(str(pos.x) + "," + str(pos.z) + "|ticks=" + str(SimWorld.tick_count) + "|chk=" + str(chk))\n'
        )
        run1 = compile_and_run_source(source, filename="sim1.obs")
        run2 = compile_and_run_source(source, filename="sim2.obs")
        self.assertTrue(run1["success"], msg=run1["diagnostics"])
        self.assertTrue(run2["success"], msg=run2["diagnostics"])
        # Bit-exact deterministic output and checksum across independent runs
        self.assertEqual(run1["execution"]["output_text"], run2["execution"]["output_text"])
        self.assertTrue(run1["execution"]["output_text"].startswith("10.0,-5.0|ticks=10|chk="))

    def test_agi_reasoning_and_persistent_memory_vector_search(self) -> None:
        source = (
            "agent ResearchAgent {\n"
            "    capabilities: [reasoning, planning, memory, self_evaluation]\n"
            '    goal: "Synthesize survival crafting mechanics"\n'
            "    autonomy: supervised\n"
            "}\n\n"
            "let plan: List[String] = reason_decompose_goal(ResearchAgent, ResearchAgent.goal)\n"
            "let score: Float64 = reason_evaluate_plan(ResearchAgent, plan)\n"
            'memory_store(ResearchAgent, "episodic", "mem_1", "Player forged iron axe near river")\n'
            'memory_store(ResearchAgent, "semantic", "mem_2", "Volcanic obsidian requires diamond pickaxe")\n'
            'let recall_1: String = memory_recall(ResearchAgent, "mem_1")\n'
            'let hits: List[String] = memory_search(ResearchAgent, "obsidian volcanic pickaxe")\n'
            'print("steps=" + str(len(plan)) + "|score=" + str(score))\n'
            "print(recall_1)\n"
            "print(hits[0])\n"
        )
        res = compile_and_run_source(source, filename="agi_memory.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        stdout = res["execution"]["stdout"]
        self.assertEqual(stdout[0], "steps=4|score=0.92")
        self.assertEqual(stdout[1], "Player forged iron axe near river")
        self.assertIn("Volcanic obsidian requires diamond pickaxe", stdout[2])

    def test_scene_graph_and_gltf_interoperability_export(self) -> None:
        source = (
            'let sc: Scene = scene_create("BlenderInteropStage")\n'
            'scene_add_node(sc, "MainCamera", "PerspectiveCamera", 0.0, 5.0, -15.0)\n'
            'scene_add_node(sc, "HeroMesh", "SkinnedMesh", 2.0, 0.0, 4.0)\n'
            "let gltf_json: String = scene_export_gltf_summary(sc)\n"
            "print(gltf_json)\n"
        )
        res = compile_and_run_source(source, filename="scene_gltf.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        parsed_gltf = json.loads(res["execution"]["output_text"])
        self.assertEqual(parsed_gltf["asset"]["version"], "2.0")
        self.assertEqual(len(parsed_gltf["nodes"]), 2)
        self.assertEqual(parsed_gltf["nodes"][1]["name"], "HeroMesh")

    def test_full_agi_world_simulation_example_with_stdlib_imports_and_formatter(self) -> None:
        example_path = Path(__file__).resolve().parent.parent / "examples" / "agi_world_simulation.obs"
        self.assertTrue(example_path.is_file())
        source = example_path.read_text(encoding="utf-8")

        res = compile_and_run_source(
            source,
            filename="agi_world_simulation.obs",
            filepath=str(example_path),
        )
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(len(res["execution"]["stdout"]), 5)
        self.assertIn("World: FantasyWorld | AI: WorldIntelligence | Ticks: 60", res["execution"]["stdout"][0])

        # Verify canonical formatter handles EngineDecl (`world`, `agent`, `npc`) idempotently
        formatted = format_source(source, filename="agi_world_simulation.obs")
        is_idempotent, _ = check_formatted(formatted, filename="agi_world_simulation.obs")
        self.assertTrue(is_idempotent)


if __name__ == "__main__":
    unittest.main()
