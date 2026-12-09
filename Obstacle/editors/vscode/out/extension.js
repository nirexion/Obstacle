"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.activate = activate;
exports.deactivate = deactivate;

const path = require("path");
const cp = require("child_process");
const vscode = require("vscode");
const { LanguageClient } = require("vscode-languageclient/node");

let client;
let obstacleTerminal;

function getObsCommand() {
  const config = vscode.workspace.getConfiguration("obstacle");
  return config.get("executablePath", "obs");
}

function getOrCreateTerminal() {
  if (!obstacleTerminal || obstacleTerminal.exitStatus !== undefined) {
    obstacleTerminal = vscode.window.createTerminal("OBSTACLE Toolchain");
  }
  return obstacleTerminal;
}

async function startLanguageServer(context) {
  const config = vscode.workspace.getConfiguration("obstacle");
  if (!config.get("lsp.enable", true)) {
    return;
  }
  const obsExecutable = getObsCommand();
  const serverOptions = {
    command: obsExecutable,
    args: ["lsp"],
  };
  const clientOptions = {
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

async function activate(context) {
  await startLanguageServer(context);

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
    }),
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
    }),
    vscode.commands.registerCommand("obstacle.checkCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      await editor.document.save();
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} check "${editor.document.fileName}"`);
    }),
    vscode.commands.registerCommand("obstacle.formatCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      await editor.document.save();
      cp.execFile(getObsCommand(), ["fmt", editor.document.fileName], (err) => {
        if (err) {
          vscode.window.showErrorMessage(`OBSTACLE Formatter error: ${err.message}`);
        }
      });
    }),
    vscode.commands.registerCommand("obstacle.debugCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      await editor.document.save();
      const term = getOrCreateTerminal();
      term.show(true);
      term.sendText(`${getObsCommand()} debug "${editor.document.fileName}"`);
    }),
    vscode.commands.registerCommand("obstacle.restartLanguageServer", async () => {
      if (client) {
        await client.stop();
      }
      await startLanguageServer(context);
      vscode.window.showInformationMessage("OBSTACLE Language Server restarted.");
    })
  );
}

async function deactivate() {
  if (client) {
    await client.stop();
  }
}
