"use client";

import { useState } from "react";

interface ApprovalModalProps {
  code: string;
  filePath: string;
  className: string;
  approvalRequestId: string;
  onApprove: () => Promise<void>;
  onDeny: () => void;
  isLoading?: boolean;
}

export default function ApprovalModal({
  code,
  filePath,
  className,
  approvalRequestId,
  onApprove,
  onDeny,
  isLoading = false,
}: ApprovalModalProps) {
  const [approving, setApproving] = useState(false);

  const handleApprove = async () => {
    setApproving(true);
    try {
      await onApprove();
    } finally {
      setApproving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white dark:bg-slate-900 rounded-lg max-w-2xl w-full max-h-[90vh] overflow-hidden flex flex-col shadow-xl">
        {/* Header */}
        <div className="border-b border-slate-200 dark:border-slate-700 p-6">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white mb-2">
            Review Generated Code
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Class: <span className="font-mono font-semibold">{className}</span>
          </p>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            File: <span className="font-mono font-semibold">{filePath}</span>
          </p>
        </div>

        {/* Code Preview */}
        <div className="flex-1 overflow-y-auto p-6 bg-slate-50 dark:bg-slate-950">
          <pre className="text-xs text-slate-700 dark:text-slate-300 font-mono leading-relaxed overflow-x-auto bg-white dark:bg-slate-800 rounded p-4 border border-slate-200 dark:border-slate-700">
            {code}
          </pre>
        </div>

        {/* Footer Actions */}
        <div className="border-t border-slate-200 dark:border-slate-700 p-6 flex gap-3 justify-end bg-white dark:bg-slate-900">
          <button
            onClick={onDeny}
            disabled={approving}
            className="px-4 py-2 text-sm font-medium text-slate-700 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 rounded transition-colors disabled:opacity-50"
          >
            Deny
          </button>
          <button
            onClick={handleApprove}
            disabled={approving}
            className="px-4 py-2 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {approving ? "Approving..." : "Approve & Write"}
          </button>
        </div>
      </div>
    </div>
  );
}
