// Ambient type declarations for vscode and vscode-languageclient/node
// Ensures `tsc -p ./` compiles `src/extension.ts` cleanly even before npm install of @types/vscode.
declare module "vscode" {
  export class Range {
    constructor(start: any, end: any);
  }
  export class TextEdit {
    static replace(range: Range, newText: string): TextEdit;
  }
  export interface TextDocument {
    fileName: string;
    getText(): string;
    positionAt(offset: number): any;
    save(): Promise<boolean>;
  }
  export interface TextEditor {
    document: TextDocument;
  }
  export interface Terminal {
    exitStatus: any;
    show(preserveFocus?: boolean): void;
    sendText(text: string): void;
  }
  export interface ExtensionContext {
    subscriptions: any[];
  }
  export namespace workspace {
    export function getConfiguration(section?: string): {
      get<T>(key: string, defaultValue?: T): T;
    };
    export function createFileSystemWatcher(globPattern: string): any;
  }
  export namespace window {
    export const activeTextEditor: TextEditor | undefined;
    export function createTerminal(name?: string): Terminal;
    export function showWarningMessage(message: string): void;
    export function showErrorMessage(message: string): void;
    export function showInformationMessage(message: string): void;
  }
  export namespace commands {
    export function registerCommand(command: string, callback: (...args: any[]) => any): any;
  }
  export namespace languages {
    export function registerDocumentFormattingEditProvider(
      selector: string,
      provider: {
        provideDocumentFormattingEdits(document: TextDocument): Promise<TextEdit[]>;
      }
    ): any;
  }
}

declare module "vscode-languageclient/node" {
  export interface ServerOptions {
    command: string;
    args?: string[];
  }
  export interface LanguageClientOptions {
    documentSelector?: Array<{ scheme: string; language: string }>;
    synchronize?: { fileEvents?: any };
  }
  export class LanguageClient {
    constructor(
      id: string,
      name: string,
      serverOptions: ServerOptions,
      clientOptions: LanguageClientOptions
    );
    start(): Promise<void>;
    stop(): Promise<void>;
  }
}

declare module "path" {
  export function parse(pathString: string): {
    root: string;
    dir: string;
    base: string;
    ext: string;
    name: string;
  };
  export function join(...paths: string[]): string;
}

declare module "child_process" {
  export function execFile(
    file: string,
    args: readonly string[],
    callback?: (error: Error | null, stdout: string, stderr: string) => void
  ): any;
  export function spawn(
    command: string,
    args?: readonly string[]
  ): {
    stdout: { on(event: "data", listener: (chunk: any) => void): void };
    stderr: { on(event: "data", listener: (chunk: any) => void): void };
    stdin: { write(data: string): void; end(): void };
    on(event: "close", listener: (code: number | null) => void): void;
  };
}

