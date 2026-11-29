import React, { useState, useEffect, useCallback } from 'react';
import {
  FolderTree,
  Search,
  RefreshCw,
  Folder,
  FileText,
  FileCode,
  FileSpreadsheet,
  Image as ImageIcon,
  File,
  Eye,
  ExternalLink,
  Plus,
  AlertTriangle,
  CheckCircle2,
  X,
  Shield,
  Clock,
  HardDrive,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import { ApprovedDirectoryItem, FileItem, ReadDocumentResponse } from '../types';

interface CategoryFilter {
  id: string;
  label: string;
  extension?: string;
  extensions?: string[];
}

const CATEGORIES: CategoryFilter[] = [
  { id: 'all', label: 'All Files' },
  { id: 'documents', label: 'Documents', extensions: ['.pdf', '.txt', '.md', '.docx'] },
  { id: 'code', label: 'Code & Config', extensions: ['.py', '.ts', '.rs', '.js', '.json', '.html', '.css', '.yaml', '.yml'] },
  { id: 'data', label: 'Data & Tables', extensions: ['.csv', '.sql', '.json', '.log'] },
  { id: 'images', label: 'Images', extensions: ['.png', '.jpg', '.jpeg', '.svg', '.gif'] },
];

export const FilesPage: React.FC = () => {
  const [directories, setDirectories] = useState<ApprovedDirectoryItem[]>([]);
  const [selectedDirId, setSelectedDirId] = useState<string>('');
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [files, setFiles] = useState<FileItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // New Folder Modal State
  const [showCreateFolderModal, setShowCreateFolderModal] = useState<boolean>(false);
  const [newFolderName, setNewFolderName] = useState<string>('');
  const [createFolderParentId, setCreateFolderParentId] = useState<string>('');
  const [isCreatingFolder, setIsCreatingFolder] = useState<boolean>(false);

  // Document Preview Modal State
  const [previewDoc, setPreviewDoc] = useState<ReadDocumentResponse | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);

  // Opening File State
  const [openingFilePath, setOpeningFilePath] = useState<string | null>(null);

  // Load Approved Directories
  const loadDirectories = useCallback(async () => {
    try {
      const dirs = await apiService.getApprovedDirectories();
      setDirectories(dirs);
      if (dirs.length > 0 && !selectedDirId) {
        // Keep default or first directory
      }
    } catch (err: unknown) {
      console.error('Failed to load approved directories:', err);
    }
  }, [selectedDirId]);

  // Execute File Search
  const executeSearch = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      let extFilter: string | undefined = undefined;
      const cat = CATEGORIES.find((c) => c.id === selectedCategory);
      if (cat && cat.extensions && cat.extensions.length === 1) {
        extFilter = cat.extensions[0];
      }

      const results = await apiService.searchFiles({
        query: searchQuery.trim(),
        extension: extFilter,
        directoryId: selectedDirId || undefined,
        maxResults: 60,
      });

      // Local multi-extension filtering if category has multiple extensions
      if (cat && cat.extensions && cat.extensions.length > 1) {
        const allowed = new Set(cat.extensions.map((e) => e.toLowerCase()));
        setFiles(results.filter((f) => allowed.has(f.extension.toLowerCase())));
      } else {
        setFiles(results);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg);
      setFiles([]);
    } finally {
      setIsLoading(false);
    }
  }, [searchQuery, selectedCategory, selectedDirId]);

  useEffect(() => {
    loadDirectories();
  }, [loadDirectories]);

  useEffect(() => {
    const timer = setTimeout(() => {
      executeSearch();
    }, 250);
    return () => clearTimeout(timer);
  }, [executeSearch]);

  const handleOpenFile = async (file: FileItem) => {
    setOpeningFilePath(file.path);
    setActionNotice(null);
    try {
      const res = await apiService.openFile(file.path);
      setActionNotice({ type: 'success', message: res.message });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', message: msg });
    } finally {
      setOpeningFilePath(null);
    }
  };

  const handlePreviewFile = async (file: FileItem) => {
    setIsLoadingPreview(true);
    setActionNotice(null);
    try {
      const doc = await apiService.readDocument(file.path, 40000);
      setPreviewDoc(doc);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', message: `Preview unavailable: ${msg}` });
    } finally {
      setIsLoadingPreview(false);
    }
  };

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFolderName.trim()) return;

    setIsCreatingFolder(true);
    setActionNotice(null);
    try {
      const res = await apiService.createFolder(
        newFolderName.trim(),
        createFolderParentId || (directories[0]?.id ?? undefined)
      );
      setActionNotice({ type: 'success', message: res.message });
      setShowCreateFolderModal(false);
      setNewFolderName('');
      executeSearch();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', message: `Folder creation failed: ${msg}` });
    } finally {
      setIsCreatingFolder(false);
    }
  };

  const getFileIcon = (ext: string) => {
    const e = ext.toLowerCase();
    if (['.pdf', '.txt', '.md', '.docx'].includes(e)) {
      return <FileText className="w-4 h-4 text-rose-400" />;
    }
    if (['.py', '.ts', '.rs', '.js', '.json', '.html', '.css', '.yaml', '.yml'].includes(e)) {
      return <FileCode className="w-4 h-4 text-emerald-400" />;
    }
    if (['.csv', '.sql', '.xlsx'].includes(e)) {
      return <FileSpreadsheet className="w-4 h-4 text-cyan-400" />;
    }
    if (['.png', '.jpg', '.jpeg', '.svg', '.gif'].includes(e)) {
      return <ImageIcon className="w-4 h-4 text-purple-400" />;
    }
    return <File className="w-4 h-4 text-slate-400" />;
  };

  const isPreviewSupported = (ext: string) => {
    const supported = [
      '.txt', '.md', '.json', '.csv', '.log', '.py', '.rs', '.ts', '.js',
      '.html', '.css', '.xml', '.yaml', '.yml', '.ini', '.cfg', '.sql', '.pdf'
    ];
    return supported.includes(ext.toLowerCase());
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={FolderTree}
        title="Files & Folders"
        subtitle="Safe Windows file discovery, extension filtering, document previewing, and controlled folder creation"
      />

      {/* Action Notification Banner */}
      {actionNotice && (
        <div
          className={`p-4 rounded-xl flex items-center justify-between border ${
            actionNotice.type === 'success'
              ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
              : 'bg-rose-950/40 border-rose-800 text-rose-200'
          }`}
        >
          <div className="flex items-center gap-3 text-sm">
            {actionNotice.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            ) : (
              <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
            )}
            <span>{actionNotice.message}</span>
          </div>
          <button
            onClick={() => setActionNotice(null)}
            className="p-1 hover:bg-white/10 rounded-lg text-slate-400 hover:text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Main Search & Control Bar */}
      <div className="hevika-glass rounded-2xl p-5 border-slate-800/80 space-y-4">
        <div className="flex flex-col md:flex-row gap-3">
          {/* Search Input */}
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search files by name (e.g., report, analysis, invoice)..."
              className="w-full pl-10 pr-10 py-2.5 bg-slate-900/80 border border-slate-800 rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/20 font-mono transition-colors"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {/* Directory Selector */}
          <div className="w-full md:w-56 shrink-0">
            <select
              value={selectedDirId}
              onChange={(e) => setSelectedDirId(e.target.value)}
              aria-label="Filter by approved directory"
              className="w-full py-2.5 px-3 bg-slate-900/80 border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50 font-mono transition-colors"
            >
              <option value="">All Approved Dirs</option>
              {directories.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label} {d.is_default ? '(Default)' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Top Actions: Create Folder & Refresh */}
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                setCreateFolderParentId(selectedDirId || (directories[0]?.id ?? ''));
                setShowCreateFolderModal(true);
              }}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-cyan-600/20 border border-cyan-500/40 text-cyan-300 hover:bg-cyan-600/30 text-xs font-semibold transition-colors"
            >
              <Plus className="w-4 h-4" />
              <span>New Folder</span>
            </button>
            <button
              onClick={executeSearch}
              disabled={isLoading}
              title="Refresh Files"
              className="p-2.5 rounded-xl bg-slate-900/80 border border-slate-800 text-slate-400 hover:text-white hover:bg-slate-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Category Pills */}
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-800/60">
          <span className="text-xs font-mono text-slate-500 mr-1 flex items-center gap-1">
            <Folder className="w-3.5 h-3.5 text-slate-400" /> Filter:
          </span>
          {CATEGORIES.map((cat) => (
            <button
              key={cat.id}
              onClick={() => setSelectedCategory(cat.id)}
              className={`px-3 py-1 rounded-lg text-xs font-mono transition-colors ${
                selectedCategory === cat.id
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-semibold'
                  : 'bg-slate-900/50 text-slate-400 border border-slate-800 hover:text-slate-200 hover:bg-slate-800/60'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>
      </div>

      {/* Files List / Table */}
      <div className="hevika-glass rounded-2xl border-slate-800/80 overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-mono text-slate-400">
            <HardDrive className="w-4 h-4 text-cyan-400" />
            <span>
              Found <strong className="text-white">{files.length}</strong> file(s) in approved boundaries
            </span>
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-slate-500 font-mono">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>Canonicalized & Sandboxed</span>
          </div>
        </div>

        {error ? (
          <div className="p-8 text-center space-y-3">
            <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto" />
            <p className="text-sm text-rose-300 font-mono">{error}</p>
            <p className="text-xs text-slate-500">
              Please verify that 'file_search' permission is enabled in Security & Privacy settings.
            </p>
          </div>
        ) : isLoading ? (
          <div className="p-12 text-center space-y-3">
            <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto" />
            <p className="text-xs font-mono text-slate-400">Searching approved directories...</p>
          </div>
        ) : files.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <Folder className="w-10 h-10 text-slate-600 mx-auto" />
            <p className="text-sm font-semibold text-slate-300">No matching files found</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Searches are strictly bounded to approved user locations (Documents, Downloads, Desktop, Pictures) to preserve system integrity.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 bg-slate-900/30">
                  <th className="py-3 px-4 font-semibold">Name</th>
                  <th className="py-3 px-4 font-semibold">Type</th>
                  <th className="py-3 px-4 font-semibold">Size</th>
                  <th className="py-3 px-4 font-semibold">Modified</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {files.map((file) => (
                  <tr key={file.path} className="hover:bg-slate-900/40 transition-colors">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3 max-w-md">
                        <div className="p-2 rounded-lg bg-slate-900 border border-slate-800 shrink-0">
                          {getFileIcon(file.extension)}
                        </div>
                        <div className="truncate">
                          <span className="font-semibold text-white block truncate" title={file.name}>
                            {file.name}
                          </span>
                          <span className="text-[10px] text-slate-500 block truncate" title={file.path}>
                            {file.path}
                          </span>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300 text-[10px] uppercase font-bold border border-slate-700">
                        {file.extension.replace('.', '') || 'FILE'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-400">{file.size_formatted}</td>
                    <td className="py-3 px-4 text-slate-400 whitespace-nowrap">
                      <div className="flex items-center gap-1.5 text-[11px]">
                        <Clock className="w-3 h-3 text-slate-500" />
                        <span>{new Date(file.modified_at).toLocaleDateString()}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        {isPreviewSupported(file.extension) && (
                          <button
                            onClick={() => handlePreviewFile(file)}
                            disabled={isLoadingPreview}
                            title="Preview Content"
                            className="px-2.5 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-700 border border-slate-700 text-slate-300 hover:text-white text-xs flex items-center gap-1 transition-colors"
                          >
                            <Eye className="w-3.5 h-3.5 text-cyan-400" />
                            <span>Preview</span>
                          </button>
                        )}
                        <button
                          onClick={() => handleOpenFile(file)}
                          disabled={openingFilePath === file.path}
                          title="Open in Windows Default Application"
                          className="px-2.5 py-1.5 rounded-lg bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/40 text-cyan-300 text-xs flex items-center gap-1 transition-colors"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                          <span>{openingFilePath === file.path ? 'Opening...' : 'Open'}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Folder Modal */}
      {showCreateFolderModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fadeIn">
          <div className="hevika-glass border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <Folder className="w-5 h-5 text-cyan-400" />
                <h3 className="text-base font-semibold text-white">Create New Folder</h3>
              </div>
              <button
                onClick={() => setShowCreateFolderModal(false)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreateFolder} className="space-y-4">
              <div>
                <label className="block text-xs font-mono text-slate-400 mb-1.5">
                  Destination Directory
                </label>
                <select
                  value={createFolderParentId}
                  onChange={(e) => setCreateFolderParentId(e.target.value)}
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50 font-mono"
                >
                  {directories.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.label} ({d.path})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-400 mb-1.5">
                  Folder Name
                </label>
                <input
                  type="text"
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  placeholder="e.g., Q4 Reports or Project Archive"
                  autoFocus
                  required
                  maxLength={64}
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 font-mono"
                />
                <p className="text-[10px] text-slate-500 mt-1">
                  Must not contain Windows illegal characters: \ / : * ? " &lt; &gt; |
                </p>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex items-start gap-2.5 text-xs text-slate-400">
                <Shield className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  The folder will be securely created inside your selected approved user folder with full audit logging.
                </span>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateFolderModal(false)}
                  disabled={isCreatingFolder}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isCreatingFolder || !newFolderName.trim()}
                  className="px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-colors flex items-center gap-1.5 disabled:opacity-50"
                >
                  {isCreatingFolder ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Creating...</span>
                    </>
                  ) : (
                    <span>Create Folder</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Document Preview Modal */}
      {previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="hevika-glass border-slate-800 rounded-2xl max-w-3xl w-full p-6 shadow-2xl space-y-4 max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 shrink-0">
              <div className="flex items-center gap-2">
                <FileText className="w-5 h-5 text-cyan-400" />
                <div>
                  <h3 className="text-base font-semibold text-white leading-tight">
                    {previewDoc.file_name}
                  </h3>
                  <span className="text-[10px] text-slate-400 font-mono block truncate max-w-xl">
                    {previewDoc.file_path}
                  </span>
                </div>
              </div>
              <button
                onClick={() => setPreviewDoc(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {previewDoc.is_truncated && (
              <div className="p-2.5 rounded-lg bg-amber-950/40 border border-amber-800/80 text-amber-300 text-xs flex items-center gap-2 shrink-0 font-mono">
                <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
                <span>
                  Large file preview: Showing the first {previewDoc.total_characters.toLocaleString()} characters.
                </span>
              </div>
            )}

            {/* Content box */}
            <div className="flex-1 overflow-y-auto p-4 rounded-xl bg-slate-950 border border-slate-800 font-mono text-xs text-slate-200 whitespace-pre-wrap leading-relaxed select-text">
              {previewDoc.content || '(Empty file)'}
            </div>

            <div className="flex items-center justify-between pt-3 border-t border-slate-800 shrink-0">
              <span className="text-xs font-mono text-slate-400">
                {previewDoc.extension.toUpperCase()} • {(previewDoc.size_bytes / 1024).toFixed(1)} KB
              </span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    apiService.openFile(previewDoc.file_path);
                  }}
                  className="px-4 py-2 rounded-xl bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/40 text-cyan-300 text-xs font-semibold flex items-center gap-1.5 transition-colors"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>Open in Default App</span>
                </button>
                <button
                  onClick={() => setPreviewDoc(null)}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition-colors"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
