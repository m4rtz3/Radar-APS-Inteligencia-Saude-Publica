"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BookOpenCheck,
  Check,
  Copy,
  FileText,
  Info,
  Send,
  ShieldCheck,
} from "lucide-react";

import type { ChatCitation, ChatResponse } from "@/lib/types";

type ChatMessage = {
  id: string;
  role: "assistant" | "user";
  content: string;
  response?: ChatResponse;
  error?: boolean;
};

const welcomeMessage: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "Olá! Posso ajudar a localizar orientações nos protocolos clínicos disponíveis. As respostas são baseadas somente nos trechos recuperados e incluem citações para conferência.",
};

function isChatResponse(value: unknown): value is ChatResponse {
  if (!value || typeof value !== "object") return false;
  const response = value as Partial<ChatResponse>;
  return (
    typeof response.resposta === "string" &&
    typeof response.encontrou_embasamento === "boolean" &&
    ["baixo", "medio", "alto"].includes(response.nivel_confianca ?? "") &&
    Array.isArray(response.citacoes) &&
    typeof response.aviso_clinico === "string"
  );
}

function confidenceLabel(level: ChatResponse["nivel_confianca"]): string {
  return { baixo: "Baixa confiança", medio: "Confiança moderada", alto: "Alta confiança" }[level];
}

function formatDocumentLabel(document: string): string {
  const readable = document.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  return readable
    ? `${readable.charAt(0).toLocaleUpperCase("pt-BR")}${readable.slice(1)}`
    : "Documento sem título";
}

function CitationButton({
  citation,
  index,
  active,
  onClick,
}: {
  citation: ChatCitation;
  index: number;
  active: boolean;
  onClick: () => void;
}) {
  const documentLabel = formatDocumentLabel(citation.documento);

  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      aria-label={`Fonte ${index + 1}: ${documentLabel}, ${citation.capitulo || "seção não informada"}, página ${citation.pagina}`}
      title={`Identificador original: ${citation.documento}`}
      className={`mt-2 flex w-full items-center gap-3 rounded-sm border px-3 py-2.5 text-left transition ${
        active
          ? "border-teal-700 bg-teal-50"
          : "border-slate-200 bg-white hover:border-teal-700 hover:bg-slate-50"
      }`}
    >
      <span className="flex size-8 shrink-0 items-center justify-center rounded-sm border border-slate-200 bg-white font-mono text-xs font-semibold text-teal-800 tabular-nums">
        [{index + 1}]
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-xs font-semibold text-slate-900">
          {documentLabel}
        </span>
        <span className="mt-0.5 block truncate text-[11px] text-slate-500">
          {citation.capitulo || "Protocolo"} · p. {citation.pagina}
        </span>
      </span>
      <span className="sr-only">Identificador original: {citation.documento}</span>
      {active && <Check size={16} className="shrink-0 text-teal-800" aria-hidden="true" />}
    </button>
  );
}

export function ChatWorkspace() {
  const searchParams = useSearchParams();
  const presetQuestion = searchParams.get("question");
  const presetContext = searchParams.get("context");
  const presetIbge = searchParams.get("codigo_ibge");
  const presetNome = searchParams.get("municipio");
  const presetRegiao = searchParams.get("regiao_saude");
  const presetPop = searchParams.get("populacao_estimada");
  const presetUbs = searchParams.get("qtd_ubs");
  const presetEsf = searchParams.get("cobertura_esf_pct");
  const presetTaxa = searchParams.get("taxa_icsap_100k");
  const presetVul = searchParams.get("indice_vulnerabilidade");

  const municipioContext =
    presetIbge || presetNome || presetRegiao || presetTaxa || presetVul
      ? {
          codigo_ibge: presetIbge && /^\d{6}$/.test(presetIbge) ? presetIbge : null,
          nome: presetNome || null,
          regiao_saude: presetRegiao || null,
          populacao_estimada: presetPop ? Number(presetPop) : null,
          qtd_ubs: presetUbs ? Number(presetUbs) : null,
          cobertura_esf_pct: presetEsf ? Number(presetEsf) : null,
          taxa_icsap_100k: presetTaxa ? Number(presetTaxa) : null,
          indice_vulnerabilidade: presetVul ? Number(presetVul) : null,
        }
      : null;
  const contextTerms = presetContext
    ? presetContext
        .split("Internações ICSAP por condição:")[1]
        ?.split(". Taxa ICSAP")[0]
        ?.split(";")
        .map((item) => item.trim())
        .map((item) => {
          const match = item.match(/^(.+?):\s*([\d.]+)$/);
          if (!match) return null;
          const count = Number(match[2].replace(/\./g, ""));
          return count > 0 ? match[1].trim() : null;
        })
        .filter((name): name is string => Boolean(name))
        .slice(0, 3) ?? []
    : [];
  const [messages, setMessages] = useState<ChatMessage[]>([welcomeMessage]);
  const [draft, setDraft] = useState(() => presetQuestion ?? "");
  useEffect(() => {
    if (presetQuestion) {
      setDraft((current) => current || presetQuestion);
    }
  }, [presetQuestion]);
  const [selectedCitation, setSelectedCitation] = useState<ChatCitation | null>(null);
  const [copyStatus, setCopyStatus] = useState<"copied" | "error" | null>(null);
  const [sending, setSending] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);
  const messagesContainer = useRef<HTMLDivElement>(null);
  const clinicalWarning = messages.find(
    (message) => message.response?.aviso_clinico,
  )?.response?.aviso_clinico;

  useEffect(() => {
    messagesContainer.current?.scrollTo({
      top: messagesContainer.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, sending]);

  function selectCitation(citation: ChatCitation) {
    setSelectedCitation(citation);
    setCopyStatus(null);
  }

  async function copySelectedExcerpt() {
    if (!selectedCitation) return;
    if (!navigator.clipboard?.writeText) {
      setCopyStatus("error");
      return;
    }

    try {
      await navigator.clipboard.writeText(selectedCitation.trecho_literal);
      setCopyStatus("copied");
    } catch (error) {
      if (error instanceof DOMException || error instanceof TypeError) {
        setCopyStatus("error");
        return;
      }
      throw error;
    }
  }

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || sending) return;

    setDraft("");
    setSending(true);
    setRequestError(null);
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", content: question },
    ]);

    const historyPayload = messages
      .filter((item) => item.id !== "welcome" && !item.error)
      .slice(-6)
      .map((item) => ({
        role: item.role,
        content: item.content,
      }));

    try {
      const response = await fetch("/api/v1/chat/protocolos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: question,
          context: presetContext,
          municipio_context: municipioContext,
          history: historyPayload,
          search_terms: contextTerms,
          top_k: presetContext || municipioContext ? 10 : 5,
        }),
      });
      if (!response.ok) {
        const detail = await response.text();
        throw new Error(`O serviço respondeu HTTP ${response.status}. ${detail}`);
      }
      const payload: unknown = await response.json();
      if (!isChatResponse(payload)) {
        throw new Error("A resposta do serviço não corresponde ao formato esperado.");
      }
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: payload.resposta,
          response: payload,
        },
      ]);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Não foi possível consultar os protocolos.";
      setRequestError(message);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content:
            "Não consegui consultar os protocolos agora. Verifique a conexão com a API e tente novamente.",
          error: true,
        },
      ]);
    } finally {
      setSending(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-1 flex-col px-4 pb-8 pt-5 sm:px-6 sm:pt-6 lg:px-8 lg:pt-8">
      <div className="mb-5">
        <div>
          <div className="mb-1.5 inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-teal-800">
            <BookOpenCheck size={15} />
            Acervo de protocolos clínicos
          </div>
          <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">
            Consulta com referência documental
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm leading-5 text-slate-500">
            Respostas informativas baseadas em trechos recuperados dos protocolos nacionais.
          </p>
        </div>
      </div>

      {presetContext && (
        <details className="mb-4 rounded-sm border border-teal-100 bg-teal-50 px-3 py-2.5 text-xs text-teal-900">
          <summary className="flex cursor-pointer list-none items-start gap-2.5 font-medium">
            <Info size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
            <span>
              Contexto municipal carregado pela URL.{" "}
              <span className="underline decoration-teal-300 underline-offset-2">
                Ver indicadores enviados
              </span>
            </span>
          </summary>
          <p className="mt-2 border-t border-teal-100 pt-2 leading-5 text-teal-800">
            {presetContext}
          </p>
        </details>
      )}

      {clinicalWarning && (
        <p role="note" className="mb-4 flex items-start gap-2 border-l-2 border-amber-700 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
          <ShieldCheck size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
          {clinicalWarning}
        </p>
      )}

      <div className="grid min-h-0 flex-1 gap-4 xl:min-h-[620px] xl:grid-cols-[minmax(0,1.55fr)_minmax(320px,0.8fr)]">
        <section className="flex min-h-[420px] flex-col overflow-hidden rounded-md border border-slate-200 bg-white xl:min-h-[620px]">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-slate-200 px-3 py-3 sm:px-5">
            <div>
              <h2 className="text-sm font-semibold text-slate-950">Conversa</h2>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Protocolos nacionais disponíveis
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
              <span className="size-1.5 rounded-full bg-teal-700" />
              Pronto para consultar
            </span>
          </div>

          <div ref={messagesContainer} className="min-h-0 flex-1 overflow-y-auto px-3 py-2 sm:px-5">
            {messages.map((message) => (
              <article
                key={message.id}
                className="border-b border-slate-200 py-4 last:border-b-0"
              >
                {message.role === "user" ? (
                  <>
                    <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-500">
                      Pergunta
                    </p>
                    <p className="mt-2 rounded-sm border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm leading-6 text-slate-800">
                      {message.content}
                    </p>
                  </>
                ) : (
                  <>
                    <div className="mb-1 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                      <p className={`text-[10px] font-semibold uppercase tracking-[0.1em] ${message.error ? "text-amber-800" : "text-teal-800"}`}>
                        {message.error ? "Falha na consulta" : message.response ? "Resposta" : "Assistente"}
                      </p>
                      {message.response && (
                        <p className="flex flex-wrap items-center gap-x-2 text-[11px] text-slate-500">
                          <span>{confidenceLabel(message.response.nivel_confianca)}</span>
                          <span aria-hidden="true">·</span>
                          <span className={message.response.encontrou_embasamento ? "text-teal-800" : "text-amber-800"}>
                            {message.response.encontrou_embasamento ? "Com embasamento" : "Sem evidência local"}
                          </span>
                        </p>
                      )}
                      {message.error && <AlertCircle size={14} className="text-amber-800" aria-hidden="true" />}
                    </div>
                    <p className={`whitespace-pre-wrap text-sm leading-6 ${message.error ? "text-amber-900" : "text-slate-700"}`}>
                      {message.content}
                      {message.response && message.response.citacoes.length > 0 && (
                        <span className="ml-1 inline-flex gap-1.5">
                          {message.response.citacoes.map((citation, index) => (
                            <button
                              key={`ref-${citation.documento}-${citation.pagina}-${index}`}
                              type="button"
                              onClick={() => selectCitation(citation)}
                              aria-label={`Inspecionar fonte ${index + 1}: ${formatDocumentLabel(citation.documento)}`}
                              className="font-semibold text-teal-800 underline decoration-slate-300 underline-offset-2 hover:decoration-teal-800"
                            >
                              [{index + 1}]
                            </button>
                          ))}
                        </span>
                      )}
                    </p>
                    {message.response && message.response.citacoes.length > 0 && (
                      <>
                        <div className="mt-3 max-w-[560px] border-t border-slate-200 pt-2.5">
                          <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-500">
                            Fontes
                          </p>
                          {message.response.citacoes.map((citation, index) => (
                            <CitationButton
                              key={`${citation.documento}-${citation.pagina}-${index}`}
                              citation={citation}
                              index={index}
                              active={
                                selectedCitation?.documento === citation.documento &&
                                selectedCitation.pagina === citation.pagina &&
                                selectedCitation.trecho_literal === citation.trecho_literal
                              }
                              onClick={() => selectCitation(citation)}
                            />
                          ))}
                        </div>
                      </>
                    )}
                  </>
                )}
              </article>
            ))}
            {sending && (
              <div className="flex items-center gap-2 border-b border-slate-200 py-4 text-sm text-slate-500">
                  <span className="flex gap-1">
                    <span className="typing-dot" />
                    <span className="typing-dot animation-delay-150" />
                    <span className="typing-dot animation-delay-300" />
                  </span>
                  Buscando evidências nos protocolos…
              </div>
            )}
          </div>

          {requestError && (
            <div role="alert" className="border-t border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
              {requestError}
            </div>
          )}
          <form onSubmit={submitQuestion} className="border-t border-slate-200 bg-white p-3 sm:p-4">
            <label htmlFor="chat-question" className="sr-only">
              Escreva sua pergunta sobre os protocolos
            </label>
            <div className="flex items-end gap-2 rounded-sm border border-slate-200 bg-slate-50 p-2 focus-within:border-teal-700">
              <textarea
                id="chat-question"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
                maxLength={4000}
                rows={2}
                placeholder="Ex.: Quais orientações o protocolo traz para acompanhamento de hipertensão?"
                className="max-h-36 min-h-12 flex-1 resize-y bg-transparent px-2 py-2 text-sm leading-5 text-slate-800 outline-none placeholder:text-slate-400"
              />
              <button
                type="submit"
                disabled={!draft.trim() || sending}
                aria-label="Enviar pergunta"
                className="flex size-10 shrink-0 items-center justify-center rounded-sm bg-teal-800 text-white transition hover:bg-teal-900 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                <Send size={17} />
              </button>
            </div>
            <p className="mt-2 px-1 text-[10px] text-slate-500">
              Enter para enviar · Shift + Enter para nova linha
            </p>
          </form>
        </section>

        <aside className="flex min-h-[360px] flex-col overflow-y-auto rounded-md border border-slate-200 bg-white xl:sticky xl:top-24 xl:min-h-[520px] xl:max-h-[calc(100vh-7rem)]">
          <div className="border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2">
              <FileText size={16} className="text-teal-800" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-slate-950">Inspetor de evidências</h2>
            </div>
            <p className="mt-1 text-[11px] leading-4 text-slate-500">
              Fichário de conferência das fontes selecionadas.
            </p>
          </div>
          {selectedCitation ? (
            <div className="flex-1 space-y-4 p-4">
              <section>
                <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-500">
                  Documento
                </p>
                <h3 className="mt-1 text-sm font-semibold leading-5 text-slate-900">
                  {formatDocumentLabel(selectedCitation.documento)}
                </h3>
                <p className="mt-1 break-all font-mono text-[10px] text-slate-500">
                  ID original: {selectedCitation.documento}
                </p>
              </section>

              <dl className="grid grid-cols-2 gap-2">
                <div className="rounded-sm border border-slate-200 bg-slate-50 px-2.5 py-2">
                  <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                    Seção
                  </dt>
                  <dd className="mt-1 text-xs leading-5 text-slate-800">
                    {selectedCitation.capitulo || "Não informada"}
                  </dd>
                </div>
                <div className="rounded-sm border border-slate-200 bg-slate-50 px-2.5 py-2">
                  <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                    Intervalo de páginas
                  </dt>
                  <dd className="mt-1 text-xs font-semibold text-slate-900 tabular-nums">
                    p. {selectedCitation.pagina}
                  </dd>
                </div>
              </dl>

              <section>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-500">
                    Citação literal
                  </h3>
                  <button
                    type="button"
                    onClick={() => void copySelectedExcerpt()}
                    className="inline-flex items-center gap-1.5 rounded-sm border border-slate-200 px-2 py-1 text-[11px] font-semibold text-slate-700 transition hover:border-teal-700 hover:text-teal-800"
                  >
                    {copyStatus === "copied" ? (
                      <Check size={13} aria-hidden="true" />
                    ) : (
                      <Copy size={13} aria-hidden="true" />
                    )}
                    {copyStatus === "copied" ? "Trecho copiado" : "Copiar trecho"}
                  </button>
                </div>
                <blockquote className="mt-2 border-l-2 border-teal-800 bg-slate-50 px-3 py-3 text-sm leading-6 text-slate-700">
                  {selectedCitation.trecho_literal}
                </blockquote>
                {copyStatus === "error" && (
                  <p role="alert" className="mt-2 text-xs text-amber-800">
                    Não foi possível copiar. Verifique a permissão da área de transferência.
                  </p>
                )}
                {copyStatus === "copied" && (
                  <p role="status" className="mt-2 text-xs text-teal-800">
                    O trecho literal foi copiado.
                  </p>
                )}
              </section>
            </div>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center px-8 py-12 text-center">
              <FileText size={20} className="text-slate-400" aria-hidden="true" />
              <h3 className="mt-3 text-sm font-semibold text-slate-800">
                Nenhuma evidência selecionada
              </h3>
              <p className="mt-1.5 max-w-[230px] text-xs leading-5 text-slate-500">
                Selecione um marcador numérico ou uma fonte para abrir os detalhes aqui.
              </p>
            </div>
          )}
        </aside>
      </div>
    </main>
  );
}
