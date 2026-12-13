"use client";

import { useCallback, useEffect, useState } from "react";
import { Chat } from "@/components/Chat";
import { Sidebar } from "@/components/Sidebar";
import { listarEditais } from "@/lib/api";

export default function Home() {
  const [editais, setEditais] = useState<string[]>([]);
  const [selecionado, setSelecionado] = useState<string | null>(null);
  const [erroApi, setErroApi] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);

  // Busca a lista de editais na API. Os setState ficam nos callbacks da Promise.
  const carregar = useCallback((selecionar?: string) => {
    return listarEditais()
      .then((lista) => {
        setEditais(lista);
        setErroApi(null);
        setSelecionado((atual) => selecionar ?? atual ?? lista[0] ?? null);
      })
      .catch(() =>
        setErroApi("Não consegui conectar na API. Rode o back-end: uvicorn app.main:app --reload"),
      )
      .finally(() => setCarregando(false));
  }, []);

  // Carrega uma vez quando a página abre
  useEffect(() => {
    listarEditais()
      .then((lista) => {
        setEditais(lista);
        setSelecionado(lista[0] ?? null);
      })
      .catch(() =>
        setErroApi("Não consegui conectar na API. Rode o back-end: uvicorn app.main:app --reload"),
      )
      .finally(() => setCarregando(false));
  }, []);

  return (
    <main className="flex h-dvh flex-col md:flex-row">
      <Sidebar
        editais={editais}
        selecionado={selecionado}
        aoSelecionar={setSelecionado}
        aoEnviar={(id) => carregar(id)}
        erroApi={erroApi}
      />
      {selecionado ? (
        // key: trocar de edital recria o chat do zero (nova conversa)
        <Chat key={selecionado} editalId={selecionado} />
      ) : (
        <section className="grid flex-1 place-items-center p-6 text-center text-zinc-500">
          {carregando ? (
            <p className="text-sm">Carregando…</p>
          ) : (
            <div>
              <p className="text-5xl">📄</p>
              <p className="mt-4 font-medium text-zinc-700 dark:text-zinc-300">Nenhum edital selecionado</p>
              <p className="mt-1 text-sm">Envie o PDF de um edital na barra lateral para começar.</p>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
