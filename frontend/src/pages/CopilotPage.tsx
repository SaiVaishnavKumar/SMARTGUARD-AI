import React, { useEffect, useState } from 'react';
import { BookOpen, Bot, CheckCircle2, Send, Upload } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { CopilotResponse } from '../types';
import { EmptyState, ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface KnowledgeDoc {
  id: number;
  title: string;
  filename: string;
  document_type: string;
  chunk_count: number;
  created_at: string;
}

interface CopilotStatus {
  provider: string;
  llm_configured: boolean;
  mode: string;
}

export function CopilotPage() {
  const { selectedEquipmentId } = useAppContext();
  const [docs, setDocs] = useState<KnowledgeDoc[]>([]);
  const [responses, setResponses] = useState<CopilotResponse[]>([]);
  const [copilotStatus, setCopilotStatus] = useState<CopilotStatus | null>(null);
  const [query, setQuery] = useState('What inspection checks are recommended for elevated bearing vibration and temperature?');
  const [docTitle, setDocTitle] = useState('');
  const [docFile, setDocFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    const [dRes, rRes, sRes] = await Promise.all([
      api.get<KnowledgeDoc[]>('/api/knowledge/documents'),
      api.get<CopilotResponse[]>('/api/knowledge/responses?limit=10'),
      api.get<CopilotStatus>('/api/knowledge/status'),
    ]);
    setDocs(dRes.data);
    setResponses(rRes.data);
    setCopilotStatus(sRes.data);
  };

  useEffect(() => {
    loadData().catch((err) => setError(extractErrorMessage(err)));
  }, []);

  const handleQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      await api.post<CopilotResponse>('/api/knowledge/query', {
        query: query.trim(),
        equipment_id: selectedEquipmentId,
        top_k: 4,
      });
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleUploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docFile) return;
    setError(null);
    setNotice(null);
    setUploading(true);
    const fd = new FormData();
    fd.append('title', docTitle.trim() || docFile.name);
    fd.append('document_type', 'MANUAL_SOP');
    fd.append('file', docFile);
    try {
      await api.post('/api/knowledge/upload', fd);
      setDocTitle('');
      setDocFile(null);
      await loadData();
      setNotice('Document indexed and available for grounded Copilot queries.');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const handleApprove = async (id: number) => {
    setError(null);
    setNotice(null);
    try {
      await api.post(`/api/knowledge/responses/${id}/approve`);
      await loadData();
      setNotice('Guidance marked as human-approved.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Evidence-Grounded Maintenance Copilot (RAG)</h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Retrieves approved maintenance manuals & SOP chunks with source citations. Runs locally without requiring a paid LLM API key.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && (
        <div role="status" className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Knowledge Base & Upload */}
        <div className="space-y-4">
          <Panel title="Upload Approved Manual / SOP" subtitle="Supports .txt, .md, and .pdf (treated as untrusted reference text)">
            <form onSubmit={handleUploadDoc} className="space-y-2.5 text-xs">
              <input
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="Document Title (e.g. Pump Bearing SOP)"
                className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2"
              />
              <input
                type="file"
                accept=".txt,.md,.pdf"
                onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                className="w-full text-slate-300 text-xs"
              />
              <button
                type="submit"
                disabled={!docFile || uploading}
                className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-cyan-300 font-semibold disabled:opacity-40 cursor-pointer"
              >
                <Upload className="w-3.5 h-3.5" />
                {uploading ? 'Indexing document...' : 'Ingest & Index Document'}
              </button>
            </form>
          </Panel>

          <Panel title="Indexed Knowledge Base" subtitle={`${docs.length} documents chunked & embedded`}>
            <div className="space-y-2 text-xs">
              {docs.map((d) => (
                <div key={d.id} className="p-2.5 rounded-lg bg-[#0a111d] border border-slate-800 flex items-start justify-between gap-2">
                  <div>
                    <div className="font-medium text-slate-100 flex items-center gap-1.5">
                      <BookOpen className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                      {d.title}
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{d.filename} • {d.chunk_count} chunks</div>
                  </div>
                </div>
              ))}
            </div>
          </Panel>
        </div>

        {/* Copilot Query & Structured Grounded Responses */}
        <div className="xl:col-span-2 space-y-4">
          <Panel
            title="Ask Maintenance Copilot"
            subtitle={
              copilotStatus?.llm_configured
                ? `LLM enabled: ${copilotStatus.provider}. Responses are grounded in retrieved sources and require human review.`
                : 'Local retrieval is active. Configure a backend LLM provider to generate responses; source citations and human review remain required.'
            }
          >
            {!copilotStatus?.llm_configured && (
              <div className="mb-3 rounded-lg border border-amber-900/50 bg-amber-950/25 p-3 text-[11px] text-amber-200">
                To enable generated answers, set <code>LLM_PROVIDER=openai</code> and <code>OPENAI_API_KEY</code>, or
                <code> LLM_PROVIDER=gemini</code> and <code>GEMINI_API_KEY</code>, in the backend environment, then restart it.
                Never put provider keys in Vercel frontend variables.
              </div>
            )}
            <form onSubmit={handleQuery} className="flex gap-2">
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask about diagnostic evidence, sensor faults, or inspection SOP..."
                className="flex-1 bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100"
              />
              <button
                type="submit"
                disabled={loading}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
              >
                <Send className="w-3.5 h-3.5" />
                {loading ? 'Retrieving...' : 'Ask Copilot'}
              </button>
            </form>
          </Panel>

          {responses.length === 0 ? (
            <EmptyState title="No Copilot queries yet" description="Submit a maintenance question above to retrieve grounded SOP citations." />
          ) : (
            <div className="space-y-4">
              {responses.map((r) => {
                const s = r.structured_response;
                return (
                  <Panel
                    key={r.id}
                    title={r.query}
                    subtitle={`Mode: ${r.provider_mode} • ${new Date(r.created_at).toLocaleString()}`}
                    actions={
                      <div className="flex items-center gap-2">
                        <StatusBadge value={r.provider_mode} />
                        {r.human_approved ? (
                          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400 font-medium">
                            <CheckCircle2 className="w-3.5 h-3.5" /> Human Approved
                          </span>
                        ) : (
                          <button
                            onClick={() => handleApprove(r.id)}
                            className="px-2.5 py-1 rounded bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-300 text-[11px] font-medium cursor-pointer"
                          >
                            Approve Guidance
                          </button>
                        )}
                      </div>
                    }
                  >
                    <div className="space-y-3 text-xs">
                      <div className="p-2.5 rounded bg-[#0a111d] border border-slate-800">
                        <div className="font-semibold text-cyan-300 mb-0.5">Observed Evidence</div>
                        <p className="text-slate-300">{s.observed_evidence}</p>
                      </div>
                      <div className="p-2.5 rounded bg-[#0a111d] border border-slate-800">
                        <div className="font-semibold text-cyan-300 mb-0.5">Possible Interpretation</div>
                        <p className="text-slate-300">{s.possible_interpretation}</p>
                      </div>
                      <div className="p-2.5 rounded bg-[#0a111d] border border-slate-800">
                        <div className="font-semibold text-emerald-300 mb-0.5">Recommended Inspection</div>
                        <p className="text-slate-200">{s.recommended_inspection}</p>
                      </div>
                      <div className="p-2.5 rounded bg-[#0a111d] border border-slate-800">
                        <div className="font-semibold text-slate-200 mb-1.5 flex items-center gap-1.5">
                          <Bot className="w-3.5 h-3.5 text-cyan-400" />
                          Supporting Documents ({s.supporting_documents.length})
                        </div>
                        {s.supporting_documents.length === 0 ? (
                          <p className="text-amber-300">No supporting knowledge base chunks cleared similarity threshold.</p>
                        ) : (
                          <div className="space-y-1.5">
                            {s.supporting_documents.map((c) => (
                              <div key={c.chunk_id} className="p-2 rounded bg-[#080d16] border border-slate-800/80">
                                <div className="flex justify-between text-[11px] text-cyan-300 font-medium">
                                  <span>{c.document_title} — {c.section_title} (p.{c.page_number})</span>
                                  <span>Score: {c.similarity_score}</span>
                                </div>
                                <p className="text-slate-400 mt-1 whitespace-pre-line">{c.excerpt}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
                        <div className="p-2 rounded bg-slate-900/70 border border-slate-800 text-slate-300">
                          <strong>Uncertainty:</strong> {s.uncertainty}
                        </div>
                        <div className="p-2 rounded bg-amber-950/30 border border-amber-900/50 text-amber-200">
                          <strong>Human Review Required:</strong> {s.human_review_required}
                        </div>
                      </div>
                    </div>
                  </Panel>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
