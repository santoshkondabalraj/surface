"use client";

import { useState, useRef, useCallback } from "react";
import Sidebar from "@/components/layout/Sidebar";
import Header from "@/components/layout/Header";
import CodeGenerationInterface from "@/components/CodeGenerationInterface";

export default function CodeChatPage() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const abortRef = useRef<(() => void) | null>(null);
  const handleStop = useCallback(() => { abortRef.current?.(); }, []);

  return (
    <div className="flex h-full w-full overflow-hidden">
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((o) => !o)}
      />

      <div className="flex flex-col flex-1 min-w-0 relative">
        <Header
          onToggleResources={() => {}}
          resourcesOpen={false}
          onStop={handleStop}
          sidebarCollapsed={sidebarCollapsed}
          onToggleSidebar={() => setSidebarCollapsed((o) => !o)}
        />

        <div className="flex flex-1 min-h-0 relative">
          <div className="flex flex-col flex-1 min-w-0">
            <CodeGenerationInterface />
          </div>
        </div>
      </div>
    </div>
  );
}
