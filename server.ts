import express from 'express';
import { execFile } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { promisify } from 'node:util';
import { createServer as createViteServer } from 'vite';

const execFileAsync = promisify(execFile);
const ROOT_DIR = process.cwd();
const OBSTACLE_DIR = path.join(ROOT_DIR, 'Obstacle');
const NATIVE_OBS_BIN = path.join(
  OBSTACLE_DIR,
  'native',
  'rust-compiler',
  'target',
  'release',
  process.platform === 'win32' ? 'obs-native.exe' : 'obs-native'
);

async function invokePythonObsCli(args: string[]): Promise<{
  exitCode: number;
  stdout: string;
  stderr: string;
}> {
  try {
    const { stdout, stderr } = await execFileAsync(NATIVE_OBS_BIN, args, {
      cwd: ROOT_DIR,
      timeout: 8000,
    });
    return { exitCode: 0, stdout: stdout.trimEnd(), stderr: stderr.trimEnd() };
  } catch (err: unknown) {
    const e = err as { code?: number; stdout?: string; stderr?: string; message?: string };
    return {
      exitCode: typeof e.code === 'number' ? e.code : 1,
      stdout: (e.stdout || '').trimEnd(),
      stderr: (e.stderr || e.message || '').trimEnd(),
    };
  }
}

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  // GET /api/obs/native-status: Report Native Rust + C++20 OBIR VM Toolchain status
  app.get('/api/obs/native-status', async (_req, res) => {
    const ver = await invokePythonObsCli(['--version']);
    res.json({
      nativeBinaryExists: fs.existsSync(NATIVE_OBS_BIN),
      version: ver.stdout,
      architecture: 'Rust 1.75 Frontend (obstacle_compiler) + C++20 OBIR Virtual Machine (libobstacle_vm, ABI v1.0.0)',
      pythonRequired: false,
    });
  });

  // POST /api/obs/compile: Compile and optionally execute .obs source through the real Python OBSTACLE compiler & OBIR VM
  app.post('/api/obs/compile', async (req, res) => {
    const { source, filename = 'program.obs', mode = 'run' } = req.body || {};
    if (typeof source !== 'string') {
      res.status(400).json({ error: 'Missing source code string' });
      return;
    }

    const safeBase = path.basename(String(filename || 'program.obs')).replace(/[^a-zA-Z0-9._-]/g, '_');
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'obs-'));
    const tmpFile = path.join(tmpDir, safeBase);

    try {
      fs.writeFileSync(tmpFile, source, 'utf-8');
      const subcommand = mode === 'check' ? 'check' : 'run';
      const cliRes = await invokePythonObsCli([subcommand, tmpFile, '--json']);
      const parsed = JSON.parse(cliRes.stdout);
      res.json(parsed);
    } catch (err: unknown) {
      res.status(500).json({
        success: false,
        error: err instanceof Error ? err.message : String(err),
      });
    } finally {
      try {
        fs.rmSync(tmpDir, { recursive: true, force: true });
      } catch {
        // ignore cleanup error
      }
    }
  });

  // POST /api/obs/cli: Execute an actual `obs` CLI command (`run`, `check`, `build`, `fmt`, `debug`, `inspect`, `test`, `--version`, `--help`)
  app.post('/api/obs/cli', async (req, res) => {
    const { command, file, source, debugCommands } = req.body || {};
    const allowedCommands = new Set(['run', 'check', 'build', 'fmt', 'debug', 'inspect', 'test', '--version', '--help']);
    if (!allowedCommands.has(command)) {
      res.status(400).json({ error: `Unsupported CLI command: ${command}` });
      return;
    }

    if (command === '--version' || command === '--help' || command === 'test') {
      const cliRes = await invokePythonObsCli([command]);
      res.json({
        commandLine: `obs ${command}`,
        ...cliRes,
      });
      return;
    }

    // If source is provided, run in a temporary workspace
    const safeName = path.basename(String(file || 'hello.obs')).replace(/[^a-zA-Z0-9._-]/g, '_');
    if (typeof source === 'string') {
      const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'obs-cli-'));
      const tmpFile = path.join(tmpDir, safeName);
      try {
        fs.writeFileSync(tmpFile, source, 'utf-8');
        const cliArgs =
          command === 'debug'
            ? ['debug', tmpFile, '-c', typeof debugCommands === 'string' ? debugCommands : 's; s; vars; bt; c']
            : [command, tmpFile];
        const cliRes = await invokePythonObsCli(cliArgs);
        let artifactText: string | null = null;
        let formattedSource: string | null = null;
        if (command === 'build') {
          const obirPath = tmpFile.replace(/\.obs$/, '.obir');
          if (fs.existsSync(obirPath)) {
            artifactText = fs.readFileSync(obirPath, 'utf-8');
          }
        } else if (command === 'fmt' && cliRes.exitCode === 0) {
          formattedSource = fs.readFileSync(tmpFile, 'utf-8');
        }
        res.json({
          commandLine: command === 'debug' ? `obs debug ${safeName} -c "s; s; vars; bt; c"` : `obs ${command} ${safeName}`,
          ...cliRes,
          artifactText,
          formattedSource,
        });
      } finally {
        try {
          fs.rmSync(tmpDir, { recursive: true, force: true });
        } catch {
          // ignore
        }
      }
      return;
    }

    const examplePath = path.join(OBSTACLE_DIR, 'examples', safeName);
    const cliRes = await invokePythonObsCli([command, examplePath]);
    res.json({
      commandLine: `obs ${command} Obstacle/examples/${safeName}`,
      ...cliRes,
    });
  });

  // GET /api/obs/e2e-audit: Run all 11 end-to-end verification programs + CLI checks through the real Python `obs` CLI
  app.get('/api/obs/e2e-audit', async (_req, res) => {
    const cases: Array<{
      id: string;
      category: string;
      command: string;
      args: string[];
      expectedExitCode: number;
      expectedSubstring: string;
    }> = [
      {
        id: 'e2e-01',
        category: '1. Hello World',
        command: 'obs run Obstacle/examples/hello.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/hello.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'Welcome to OBSTACLE',
      },
      {
        id: 'e2e-02',
        category: '2. Variables & Reassignment',
        command: 'obs run Obstacle/examples/variables_reassignment.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/variables_reassignment.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'Final score: 320',
      },
      {
        id: 'e2e-03',
        category: '3. Arithmetic & Operator Precedence',
        command: 'obs run Obstacle/examples/arithmetic_precedence.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/arithmetic_precedence.obs')],
        expectedExitCode: 0,
        expectedSubstring: '2 + 3 * 4 = 14',
      },
      {
        id: 'e2e-04',
        category: '4. Conditional Statements',
        command: 'obs run Obstacle/examples/conditionals.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/conditionals.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'Rank S (Bonus)',
      },
      {
        id: 'e2e-05',
        category: '5. Nested Indentation Blocks',
        command: 'obs run Obstacle/examples/nested_blocks.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/nested_blocks.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'Nested block total: 51',
      },
      {
        id: 'e2e-06',
        category: '6. Loops & Range',
        command: 'obs run Obstacle/examples/loops.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/loops.obs')],
        expectedExitCode: 0,
        expectedSubstring: '0\n1\n2\n3\n4',
      },
      {
        id: 'e2e-07',
        category: '7. Functions & Recursion',
        command: 'obs run Obstacle/examples/factorial.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/factorial.obs')],
        expectedExitCode: 0,
        expectedSubstring: '120',
      },
      {
        id: 'e2e-08',
        category: '8. Static Type Errors',
        command: 'obs check Obstacle/examples/err_type_mismatch.obs',
        args: ['check', path.join(OBSTACLE_DIR, 'examples/err_type_mismatch.obs')],
        expectedExitCode: 1,
        expectedSubstring: "[SemanticError] err_type_mismatch.obs:3:1: Type mismatch in declaration of 'age'",
      },
      {
        id: 'e2e-09',
        category: '9. Undefined Variables',
        command: 'obs check Obstacle/examples/err_undefined_var.obs',
        args: ['check', path.join(OBSTACLE_DIR, 'examples/err_undefined_var.obs')],
        expectedExitCode: 1,
        expectedSubstring: "[SemanticError] err_undefined_var.obs:4:21: Undefined identifier 'undeclared_variable'",
      },
      {
        id: 'e2e-10',
        category: '10. Invalid Syntax',
        command: 'obs check Obstacle/examples/err_invalid_syntax.obs',
        args: ['check', path.join(OBSTACLE_DIR, 'examples/err_invalid_syntax.obs')],
        expectedExitCode: 1,
        expectedSubstring: "[ParseError] err_invalid_syntax.obs:3:29: Expected ')'",
      },
      {
        id: 'e2e-11',
        category: '11. Runtime Errors (OBIR VM)',
        command: 'obs run Obstacle/examples/err_runtime_div_zero.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/err_runtime_div_zero.obs')],
        expectedExitCode: 1,
        expectedSubstring: 'Division by zero',
      },
      {
        id: 'cli-check',
        category: 'CLI: obs check hello.obs',
        command: 'obs check Obstacle/examples/hello.obs',
        args: ['check', path.join(OBSTACLE_DIR, 'examples/hello.obs')],
        expectedExitCode: 0,
        expectedSubstring: '[OK] hello.obs:',
      },
      {
        id: 'cli-build',
        category: 'CLI: obs build hello.obs',
        command: 'obs build Obstacle/examples/hello.obs',
        args: ['build', path.join(OBSTACLE_DIR, 'examples/hello.obs')],
        expectedExitCode: 0,
        expectedSubstring: '[BUILD OK]',
      },
      {
        id: 'cli-version',
        category: 'CLI: obs --version',
        command: 'obs --version',
        args: ['--version'],
        expectedExitCode: 0,
        expectedSubstring: 'OBSTACLE Compiler (obs) v1.0.0',
      },
      {
        id: 'cli-multifile',
        category: '12. Multi-File Module System (import math_utils)',
        command: 'obs run Obstacle/examples/multifile/main_project.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/multifile/main_project.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'Layer output: 30\nCube output: 27',
      },
      {
        id: 'cli-fmt-check',
        category: '13. Canonical Formatter (obs fmt --check)',
        command: 'obs fmt --check Obstacle/examples/multifile/main_project.obs',
        args: ['fmt', '--check', path.join(OBSTACLE_DIR, 'examples/multifile/main_project.obs')],
        expectedExitCode: 0,
        expectedSubstring: '[FormatOK]',
      },
      {
        id: 'cli-debug',
        category: '14. OBIR-Level Debugger (obs debug)',
        command: 'obs debug Obstacle/examples/factorial.obs -c "b 5; c; bt; d; c"',
        args: ['debug', path.join(OBSTACLE_DIR, 'examples/factorial.obs'), '-c', 'b 5; c; bt; d; c'],
        expectedExitCode: 0,
        expectedSubstring: '[DEBUG TERMINATED]',
      },
      {
        id: 'cli-v1-showcase',
        category: '15. OBSTACLE v1.0 Specification Showcase (store/change/seal/action/when/match/attempt/own/agent/network/world/entity)',
        command: 'obs run Obstacle/examples/v1_showcase.obs',
        args: ['run', path.join(OBSTACLE_DIR, 'examples/v1_showcase.obs')],
        expectedExitCode: 0,
        expectedSubstring: 'OBSTACLE v1.0 execution verified',
      },
    ];

    const results = [];
    for (const c of cases) {
      const out = await invokePythonObsCli(c.args);
      const combinedOutput = (out.stdout + '\n' + out.stderr).trim();
      const passed =
        out.exitCode === c.expectedExitCode && combinedOutput.includes(c.expectedSubstring);
      results.push({
        id: c.id,
        category: c.category,
        command: c.command,
        exitCode: out.exitCode,
        expectedExitCode: c.expectedExitCode,
        output: combinedOutput,
        passed,
      });
    }

    res.json({ results });
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(ROOT_DIR, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  const PORT = 3000;
  app.listen(PORT, '0.0.0.0', () => {
    console.log(`OBSTACLE Compiler Server & Workbench listening on http://0.0.0.0:${PORT}`);
  });
}

startServer();
