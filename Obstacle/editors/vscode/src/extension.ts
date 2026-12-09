import * as path from "path";
import * as cp from "child_process";
import * as vscode from "vscode";
import {
  LanguageClient,
  LanguageClientOptions,
  ServerOptions,
} from "vscode-languageclient/node";

let client: LanguageClient | undefined;
let obstacleTerminal: vscode.Terminal | undefined;

function getObsCommand(): string {
  const config = vscode.workspace.getConfiguration("obstacle");
  return config.get<string>("executablePath", "obs");
}

function getOrCreateTerminal(): vscode.Terminal {
  if (!obstacleTerminal || obstacleTerminal.exitStatus !== undefined) {
    obstacleTerminal = vscode.window.createTerminal("OBSTACLE Toolchain");
  }
  return obstacleTerminal;
}

async function startLanguageServer(context: vscode.ExtensionContext): Promise<void> {
  const config = vscode.workspace.getConfiguration("obstacle");
  if (!config.get<boolean>("lsp.enable", true)) {
    return;
  }

  const obsExecutable = getObsCommand();
  const serverOptions: ServerOptions = {
    command: obsExecutable,
    args: ["lsp"],
  };

  const clientOptions: LanguageClientOptions = {
    documentSelector: [
      { scheme: "file", language: "obstacle" },
      { scheme: "untitled", language: "obstacle" },
    ],
    synchronize: {
      fileEvents: vscode.workspace.createFileSystemWatcher("**/*.obs"),
    },
  };

  client = new LanguageClient(
    "obstacleLanguageServer",
    "OBSTACLE Language Server (obs lsp)",
    serverOptions,
    clientOptions
  );

  await client.start();
  context.subscriptions.push(client);
}

export async function activate(context: vscode.ExtensionContext): Promise<void> {
  await startLanguageServer(context);

  // 1. Run Current File (obs run <file>)
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.runCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        vscode.window.showWarningMessage("No active .obs or .obir file to run.");
        return;
      }
      await editor.document.save();
      const filePath = editor.document.fileName;
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} run "${filePath}"`);
    })
  );

  // 2. Build Current File to OBIR (obs build <file>)
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.buildCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        vscode.window.showWarningMessage("No active .obs file to build.");
        return;
      }
      await editor.document.save();
      const filePath = editor.document.fileName;
      const parsed = path.parse(filePath);
      const outPath = path.join(parsed.dir, `${parsed.name}.obir`);
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} build "${filePath}" -o "${outPath}"`);
    })
  );

  // 3. Type-Check Current File (obs check <file>)
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.checkCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        return;
      }
      await editor.document.save();
      const filePath = editor.document.fileName;
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} check "${filePath}"`);
    })
  );

  // 4. Format Current File (obs fmt <file>)
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.formatCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        return;
      }
      await editor.document.save();
      const filePath = editor.document.fileName;
      cp.execFile(getObsCommand(), ["fmt", filePath], (err) => {
        if (err) {
          vscode.window.showErrorMessage(`OBSTACLE Formatter error: ${err.message}`);
        }
      });
    })
  );

  // 5. Debug Current File in OBIR Debugger (obs debug <file>)
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.debugCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        return;
      }
      await editor.document.save();
      const filePath = editor.document.fileName;
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} debug "${filePath}"`);
    })
  );

  // 6. Restart Language Server
  context.subscriptions.push(
    vscode.commands.registerCommand("obstacle.restartLanguageServer", async () => {
      if (client) {
        await client.stop();
      }
      await startLanguageServer(context);
      vscode.window.showInformationMessage("OBSTACLE Language Server restarted.");
    })
  );

  // Document Formatting Provider backed by `obs fmt --stdout`
  context.subscriptions.push(
    vscode.languages.registerDocumentFormattingEditProvider("obstacle", {
      provideDocumentFormattingEdits(document: vscode.TextDocument): Promise<vscode.TextEdit[]> {
        return new Promise((resolve) => {
          const proc = cp.spawn(getObsCommand(), ["fmt", "--stdin"]);
          let stdout = "";
          proc.stdout.on("data", (chunk) => {
            stdout += chunk.toString();
          });
          proc.on("close", (code) => {
            if (code === 0 && stdout && stdout !== document.getText()) {
              const fullRange = new vscode.Range(
                document.positionAt(0),
                document.positionAt(document.getText().length)
              );
              resolve([vscode.TextEdit.replace(fullRange, stdout)]);
            } else {
              resolve([]);
            }
          });
          proc.stdin.write(document.getText());
          proc.stdin.end();
        });
      },
    })
  );
}

export async function deactivate(): Promise<void> {
  if (client) {
    await client.stop();
  }
}
