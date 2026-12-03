// admin.js — painel do administrador: pedidos, produtos e usuários (CRUD).

const STATUS = {
  novo: "Novo",
  em_preparo: "Em preparo",
  enviado: "Enviado",
  entregue: "Entregue",
  cancelado: "Cancelado",
};

const $ = (id) => document.getElementById(id);

// Cria elementos de forma segura (textContent nunca executa HTML).
function h(tag, atributos = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [chave, valor] of Object.entries(atributos)) {
    if (chave === "class") el.className = valor;
    else if (chave.startsWith("on")) el.addEventListener(chave.slice(2), valor);
    else if (valor !== false && valor != null) el.setAttribute(chave, valor === true ? "" : valor);
  }
  filhos.flat().forEach((f) => el.append(f instanceof Node ? f : String(f ?? "")));
  return el;
}

async function api(url, opcoes = {}) {
  const resposta = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opcoes,
    body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
  });
  let dados = {};
  try {
    dados = await resposta.json();
  } catch (e) {}
  if (!resposta.ok) throw new Error(dados.erro || "Erro " + resposta.status);
  return dados;
}

function mensagem(texto) {
  $("admin-msg").textContent = texto || "";
}

const dinheiro = (v) => Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const dataHora = (v) => new Date(v).toLocaleString("pt-BR");

function montarTabela(tabela, colunas, linhas) {
  tabela.replaceChildren(
    h("thead", {}, h("tr", {}, colunas.map((c) => h("th", {}, c)))),
    h("tbody", {}, linhas.length ? linhas : h("tr", {}, h("td", { colspan: colunas.length }, "Nada por aqui ainda.")))
  );
}

// ---------- Entrada: só admin passa ----------
let eu = null;

async function iniciar() {
  try {
    eu = (await api("/api/auth/eu")).usuario;
  } catch (e) {
    eu = null;
  }

  const areaAdmin = $("area-admin");
  areaAdmin.replaceChildren();

  if (eu && eu.papel === "admin") {
    $("admin-login").classList.add("oculto");
    $("admin-painel").classList.remove("oculto");
    areaAdmin.append(
      h("span", { class: "ola" }, eu.nome),
      h(
        "button",
        {
          type: "button",
          class: "botao botao-pequeno botao-claro",
          onclick: async () => {
            await api("/api/auth/logout", { method: "POST" });
            location.reload();
          },
        },
        "Sair"
      )
    );
    carregarPedidos();
    return;
  }

  $("admin-painel").classList.add("oculto");
  $("admin-login").classList.remove("oculto");
  if (eu) mensagem("A conta " + eu.email + " não é de administrador. Entre com outra conta.");
}

$("form-admin-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  try {
    await api("/api/auth/login", {
      method: "POST",
      body: { email: $("adm-email").value, senha: $("adm-senha").value },
    });
    mensagem("");
    $("adm-aviso").textContent = "";
    iniciar();
  } catch (erro) {
    $("adm-aviso").textContent = erro.message;
  }
});

// ---------- Abas ----------
document.querySelectorAll(".aba").forEach((botao) => {
  botao.addEventListener("click", () => {
    document.querySelectorAll(".aba").forEach((b) => b.classList.toggle("ativa", b === botao));
    document.querySelectorAll(".painel-aba").forEach((p) => p.classList.add("oculto"));
    const nome = botao.dataset.aba;
    $("aba-" + nome).classList.remove("oculto");
    mensagem("");
    if (nome === "pedidos") carregarPedidos();
    if (nome === "produtos") carregarProdutos();
    if (nome === "usuarios") carregarUsuarios();
  });
});

// ---------- PEDIDOS ----------
$("filtro-status").addEventListener("change", carregarPedidos);

async function carregarPedidos() {
  try {
    const filtro = $("filtro-status").value;
    const pedidos = await api("/api/admin/pedidos" + (filtro ? "?status=" + filtro : ""));

    const linhas = pedidos.map((p) => {
      const seletor = h(
        "select",
        {
          onchange: async () => {
            try {
              await api("/api/admin/pedidos/" + p.id, { method: "PUT", body: { status: seletor.value } });
              mensagem("Status do pedido " + p.codigo + " atualizado.");
            } catch (erro) {
              mensagem(erro.message);
              carregarPedidos();
            }
          },
        },
        Object.entries(STATUS).map(([valor, nome]) => h("option", { value: valor, selected: valor === p.status }, nome))
      );

      return h(
        "tr",
        {},
        h("td", {}, h("strong", {}, p.codigo)),
        h("td", {}, p.nome, h("br"), h("small", {}, [p.email, p.telefone].filter(Boolean).join(" | ")), h("br"), h("small", {}, p.usuario_id ? "Conta #" + p.usuario_id : "Sem conta")),
        h("td", {}, p.pedido),
        h("td", {}, seletor),
        h("td", {}, dataHora(p.criado_em)),
        h(
          "td",
          { class: "acoes" },
          h(
            "button",
            {
              type: "button",
              class: "botao botao-pequeno botao-claro",
              onclick: async () => {
                const novo = prompt("Editar o texto do pedido " + p.codigo + ":", p.pedido);
                if (novo === null || !novo.trim()) return;
                try {
                  await api("/api/admin/pedidos/" + p.id, { method: "PUT", body: { pedido: novo } });
                  carregarPedidos();
                } catch (erro) {
                  mensagem(erro.message);
                }
              },
            },
            "Editar"
          ),
          h(
            "button",
            {
              type: "button",
              class: "botao botao-pequeno botao-perigo",
              onclick: async () => {
                if (!confirm("Excluir o pedido " + p.codigo + " de vez?")) return;
                try {
                  await api("/api/admin/pedidos/" + p.id, { method: "DELETE" });
                  carregarPedidos();
                } catch (erro) {
                  mensagem(erro.message);
                }
              },
            },
            "Excluir"
          )
        )
      );
    });

    montarTabela($("tabela-pedidos"), ["Código", "Cliente", "Pedido", "Status", "Data", "Ações"], linhas);
  } catch (erro) {
    mensagem(erro.message);
  }
}

// ---------- PRODUTOS ----------
let produtoEditando = null; // null = criando um novo

async function carregarProdutos() {
  try {
    const produtos = await api("/api/admin/produtos");
    const linhas = produtos.map((p) =>
      h(
        "tr",
        {},
        h("td", {}, p.imagem ? h("img", { src: p.imagem, alt: "", class: "mini" }) : "-"),
        h("td", {}, h("strong", {}, p.nome), h("br"), h("small", {}, p.descricao)),
        h("td", {}, dinheiro(p.preco)),
        h("td", {}, p.ativo ? "Sim" : "Não"),
        h(
          "td",
          { class: "acoes" },
          h("button", { type: "button", class: "botao botao-pequeno botao-claro", onclick: () => abrirProduto(p) }, "Editar"),
          h(
            "button",
            {
              type: "button",
              class: "botao botao-pequeno botao-perigo",
              onclick: async () => {
                if (!confirm('Excluir o produto "' + p.nome + '"?')) return;
                try {
                  await api("/api/admin/produtos/" + p.id, { method: "DELETE" });
                  carregarProdutos();
                } catch (erro) {
                  mensagem(erro.message);
                }
              },
            },
            "Excluir"
          )
        )
      )
    );
    montarTabela($("tabela-produtos"), ["Foto", "Produto", "Preço", "No site", "Ações"], linhas);
  } catch (erro) {
    mensagem(erro.message);
  }
}

function abrirProduto(produto) {
  produtoEditando = produto || null;
  $("titulo-produto").textContent = produto ? "Editar produto" : "Novo produto";
  $("prod-nome").value = produto?.nome ?? "";
  $("prod-descricao").value = produto?.descricao ?? "";
  $("prod-preco").value = produto?.preco ?? "";
  $("prod-imagem").value = produto?.imagem ?? "";
  $("prod-ativo").checked = produto ? produto.ativo : true;
  $("prod-aviso").textContent = "";
  $("dialogo-produto").showModal();
}

$("novo-produto").addEventListener("click", () => abrirProduto(null));
$("fechar-produto").addEventListener("click", () => $("dialogo-produto").close());

$("form-produto").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const corpo = {
    nome: $("prod-nome").value,
    descricao: $("prod-descricao").value,
    preco: $("prod-preco").value,
    imagem: $("prod-imagem").value,
    ativo: $("prod-ativo").checked,
  };
  try {
    if (produtoEditando) {
      await api("/api/admin/produtos/" + produtoEditando.id, { method: "PUT", body: corpo });
    } else {
      await api("/api/admin/produtos", { method: "POST", body: corpo });
    }
    $("dialogo-produto").close();
    carregarProdutos();
  } catch (erro) {
    $("prod-aviso").textContent = erro.message;
  }
});

// ---------- USUÁRIOS ----------
async function carregarUsuarios() {
  try {
    const usuarios = await api("/api/admin/usuarios");
    const linhas = usuarios.map((u) => {
      const seletor = h(
        "select",
        {
          onchange: async () => {
            try {
              await api("/api/admin/usuarios/" + u.id, { method: "PUT", body: { papel: seletor.value } });
              mensagem("Papel de " + u.nome + " atualizado.");
            } catch (erro) {
              mensagem(erro.message);
              carregarUsuarios();
            }
          },
        },
        h("option", { value: "cliente", selected: u.papel === "cliente" }, "Cliente"),
        h("option", { value: "admin", selected: u.papel === "admin" }, "Administrador")
      );

      return h(
        "tr",
        {},
        h("td", {}, u.id),
        h("td", {}, u.nome),
        h("td", {}, u.email),
        h("td", {}, seletor),
        h("td", {}, u.total_pedidos),
        h("td", {}, dataHora(u.criado_em)),
        h(
          "td",
          { class: "acoes" },
          h(
            "button",
            {
              type: "button",
              class: "botao botao-pequeno botao-perigo",
              disabled: u.id === eu.id,
              onclick: async () => {
                if (!confirm("Excluir a conta de " + u.nome + "? Os pedidos dela continuam salvos.")) return;
                try {
                  await api("/api/admin/usuarios/" + u.id, { method: "DELETE" });
                  carregarUsuarios();
                } catch (erro) {
                  mensagem(erro.message);
                }
              },
            },
            "Excluir"
          )
        )
      );
    });
    montarTabela($("tabela-usuarios"), ["ID", "Nome", "E-mail", "Papel", "Pedidos", "Criado em", "Ações"], linhas);
  } catch (erro) {
    mensagem(erro.message);
  }
}

iniciar();
