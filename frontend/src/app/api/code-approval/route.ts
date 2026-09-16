import { NextRequest, NextResponse } from "next/server";
import * as fs from "fs";
import * as path from "path";

const SANDBOX_DIRS = (process.env.CODE_GEN_SANDBOX_DIRS || "").split(",").map(d => d.trim());

function extractFilePathFromCode(code: string, className: string): string {
  // Extract package declaration: package com.custom.sterling.inventory.ue;
  const packageMatch = code.match(/package\s+([\w.]+);/);

  if (packageMatch) {
    const packageName = packageMatch[1]; // e.g., "com.custom.sterling.inventory.ue"
    const packagePath = packageName.replace(/\./g, "/"); // e.g., "com/custom/sterling/inventory/ue"
    const filePath = `src/${packagePath}/${className}.java`;
    return filePath;
  }

  // Fallback if no package found
  return `src/${className}.java`;
}

function isPathInSandbox(fullPath: string): boolean {
  // Normalize all paths to use forward slashes for consistent comparison
  const normalizedFullPath = fullPath.replace(/\\/g, '/').toLowerCase();

  return SANDBOX_DIRS.some(dir => {
    const normalizedDir = dir.replace(/\\/g, '/').toLowerCase();
    // Check if the normalized path starts with the sandbox directory
    return normalizedFullPath === normalizedDir ||
           normalizedFullPath.startsWith(normalizedDir + '/');
  });
}

export async function POST(request: NextRequest) {
  try {
    const { approval_request_id, files, code, class_name } = await request.json();

    if (!approval_request_id) {
      return NextResponse.json(
        { error: "Missing approval_request_id" },
        { status: 400 }
      );
    }

    // Handle both single file (legacy) and multiple files
    const filesToWrite = files || (code && class_name ? [{ code, class_name }] : []);

    if (!filesToWrite || filesToWrite.length === 0) {
      return NextResponse.json(
        { error: "Missing files or code/class_name" },
        { status: 400 }
      );
    }

    console.log("[Approval API] Processing approval:", approval_request_id, `(${filesToWrite.length} files)`);

    const filesWritten = [];
    const basePath = SANDBOX_DIRS[0] || "D:/Tastemaker";

    for (const fileToWrite of filesToWrite) {
      // Support both className and class_name formats
      const { code: fileCode, className: classNameFromKey, class_name: classNameSnakeCase } = fileToWrite;
      const className = classNameFromKey || classNameSnakeCase || "GeneratedClass";

      // Extract proper file path from code structure
      const relativeFilePath = extractFilePathFromCode(fileCode, className);

      // Construct full path
      const fullFilePath = path.join(basePath, relativeFilePath);

      // Validate path is in sandbox
      const sandboxValid = isPathInSandbox(fullFilePath);
      if (!sandboxValid) {
        console.error("[Approval API] Path outside sandbox:", fullFilePath);
        return NextResponse.json(
          { error: `Path outside allowed directories: ${SANDBOX_DIRS.join(", ")}` },
          { status: 403 }
        );
      }

      // Create directories if they don't exist
      const dirPath = path.dirname(fullFilePath);
      if (!fs.existsSync(dirPath)) {
        fs.mkdirSync(dirPath, { recursive: true });
        console.log("[Approval API] Created directory:", dirPath);
      }

      // Write file to disk
      fs.writeFileSync(fullFilePath, fileCode, "utf-8");
      const bytesWritten = fileCode.length;

      console.log("[Approval API] File written successfully:", {
        path: fullFilePath,
        bytes: bytesWritten,
      });

      filesWritten.push({
        file_path: fullFilePath,
        relative_path: relativeFilePath,
        bytes_written: bytesWritten,
      });
    }

    return NextResponse.json({
      success: true,
      files_written: filesWritten,
      file_path: filesWritten[0]?.file_path, // Fallback for single-file clients
      message: `Code approved and written to disk successfully (${filesWritten.length} file${filesWritten.length > 1 ? "s" : ""})`,
    });
  } catch (error) {
    console.error("[Approval API] Error:", error);
    return NextResponse.json(
      { error: `Failed to write file: ${(error as Error).message}` },
      { status: 500 }
    );
  }
}
