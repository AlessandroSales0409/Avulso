// conta.js — login, cadastro e "Meus pedidos" da conta do cliente.

const areaConta = document.getElementById("area-conta");
const dialogo = document.getElementById("dialogo-conta");
const formLogin = document.getElementById("form-login");
const formCadastro = document.getElementById("form-cadastro");
const listaPedidos = document.getElementById("meus-pedidos-conta");

const STATUS = {
  novo: "Novo",
  em_preparo: "Em preparo",
  enviado: "Enviado",
  entregue: "Entregue",
  cancelado: "Cancelado",
};

let usuarioAtual = null;

// Cria um elemento HTML de forma segura (textContent nunca executa HTML).
function criar(tag, classe, conteudo) {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (conteudo !== undefined) el.textContent = conteudo;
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

// ---------- Cabeçalho: Entrar / Olá, fulano ----------
function desenharCabecalho() {
  areaConta.replaceChildren();

  if (!usuarioAtual) {
    const entrar = criar("button", "botao botao-pequeno", "Entrar");
    entrar.type = "button";
    entrar.addEventListener("click", abrirDialogo);
    areaConta.appendChild(entrar);
    return;
  }

  areaConta.appendChild(criar("span", "ola", "Olá, " + usuarioAtual.nome.split(" ")[0]));

  if (usuarioAtual.papel === "admin") {
    const admin = criar("a", "botao botao-pequeno", "Painel admin");
    admin.href = "admin.html";
    areaConta.appendChild(admin);
  }

  const sair = criar("button", "botao botao-pequeno botao-claro", "Sair");
  sair.type = "button";
  sair.addEventListener("click", async function () {
    await api("/api/auth/logout", { method: "POST" });
    usuarioAtual = null;
    atualizarTudo();
  });
  areaConta.appendChild(sair);
}

// ---------- Janela de login / cadastro ----------
function abrirDialogo() {
  mostrarForm("login");
  dialogo.showModal();
}

function mostrarForm(qual) {
  formLogin.classList.toggle("oculto", qual !== "login");
  formCadastro.classList.toggle("oculto", qual !== "cadastro");
}

document.getElementById("ir-cadastro").addEventListener("click", () => mostrarForm("cadastro"));
document.getElementById("ir-login").addEventListener("click", () => mostrarForm("login"));
document.getElementById("fechar-dialogo").addEventListener("click", () => dialogo.close());

function aviso(id, texto) {
  document.getElementById(id).textContent = texto;
}

formLogin.addEventListener("submit", async function (evento) {
  evento.preventDefault();
  try {
    const dados = await api("/api/auth/login", {
      method: "POST",
      body: {
        email: document.getElementById("login-email").value,
        senha: document.getElementById("login-senha").value,
      },
    });
    usuarioAtual = dados.usuario;
    formLogin.reset();
    aviso("login-aviso", "");
    dialogo.close();
    atualizarTudo();
  } catch (erro) {
    aviso("login-aviso", erro.message);
  }
});

formCadastro.addEventListener("submit", async function (evento) {
  evento.preventDefault();
  try {
    const dados = await api("/api/auth/cadastro", {
      method: "POST",
      body: {
        nome: document.getElementById("cad-nome").value,
        email: document.getElementById("cad-email").value,
        senha: document.getElementById("cad-senha").value,
      },
    });
    usuarioAtual = dados.usuario;
    formCadastro.reset();
    aviso("cad-aviso", "");
    dialogo.close();
    atualizarTudo();
  } catch (erro) {
    aviso("cad-aviso", erro.message);
  }
});

// ---------- Meus pedidos (da conta logada) ----------
function desenharPedido(pedido) {
  const cartao = criar("div", "pedido-conta");

  const topo = criar("div", "pedido-conta-topo");
  topo.appendChild(criar("strong", "", pedido.codigo));
  topo.appendChild(criar("span", "etiqueta status-" + pedido.status, STATUS[pedido.status] || pedido.status));
  cartao.appendChild(topo);

  const texto = criar("p", "", pedido.pedido);
  cartao.appendChild(texto);
  cartao.appendChild(criar("small", "", new Date(pedido.criado_em).toLocaleString("pt-BR")));

  // Só dá para editar ou cancelar enquanto o pedido está "novo".
  if (pedido.status === "novo") {
    const acoes = criar("div", "acoes");

    const editar = criar("button", "botao botao-pequeno botao-claro", "Editar");
    editar.type = "button";
    editar.addEventListener("click", function () {
      const campo = criar("textarea");
      campo.value = pedido.pedido;
      campo.rows = 3;
      campo.maxLength = 1000;

      const salvar = criar("button", "botao botao-pequeno", "Salvar");
      salvar.type = "button";
      salvar.addEventListener("click", async function () {
        try {
          await api("/api/meus-pedidos/" + pedido.id, { method: "PUT", body: { pedido: campo.value } });
          carregarMeusPedidos();
        } catch (erro) {
          alert(erro.message);
        }
      });

      texto.replaceWith(campo);
      acoes.replaceChildren(salvar);
    });

    const cancelar = criar("button", "botao botao-pequeno botao-perigo", "Cancelar pedido");
    cancelar.type = "button";
    cancelar.addEventListener("click", async function () {
      if (!confirm("Cancelar o pedido " + pedido.codigo + "?")) return;
      try {
        await api("/api/meus-pedidos/" + pedido.id, { method: "DELETE" });
        carregarMeusPedidos();
      } catch (erro) {
        alert(erro.message);
      }
    });

    acoes.append(editar, cancelar);
    cartao.appendChild(acoes);
  }
  return cartao;
}

async function carregarMeusPedidos() {
  listaPedidos.replaceChildren();
  if (!usuarioAtual) {
    const p = criar("p", "", "Entre na sua conta para ver o histórico dos seus pedidos.");
    listaPedidos.appendChild(p);
    return;
  }

  try {
    const pedidos = await api("/api/meus-pedidos");
    if (pedidos.length === 0) {
      listaPedidos.appendChild(criar("p", "", "Você ainda não fez nenhum pedido."));
      return;
    }
    pedidos.forEach((p) => listaPedidos.appendChild(desenharPedido(p)));
  } catch (erro) {
    listaPedidos.appendChild(criar("p", "erro", "Não foi possível carregar seus pedidos."));
  }
}

// Se estiver logado, já deixa nome e e-mail preenchidos no formulário de contato.
function preencherContato() {
  if (!usuarioAtual) return;
  const nome = document.getElementById("nome");
  const email = document.getElementById("email");
  if (nome && !nome.value) nome.value = usuarioAtual.nome;
  if (email && !email.value) email.value = usuarioAtual.email;
}

function atualizarTudo() {
  desenharCabecalho();
  carregarMeusPedidos();
  preencherContato();
}

document.addEventListener("pedido-criado", carregarMeusPedidos);

// Ao abrir o site: descobre se já existe um login ativo.
(async function iniciar() {
  try {
    const dados = await api("/api/auth/eu");
    usuarioAtual = dados.usuario;
  } catch (erro) {
    usuarioAtual = null;
  }
  atualizarTudo();
})();
