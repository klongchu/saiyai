import fs from "node:fs";
import http from "node:http";
import https from "node:https";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");

const httpsPort = Number(process.env.HTTPS_PORT || 3443);
const frontendHost = "127.0.0.1";
const frontendPort = Number(process.env.FRONTEND_PORT || 3000);
const backendHost = "127.0.0.1";
const backendPort = Number(process.env.BACKEND_PORT || 8010);

const keyPath = path.join(rootDir, "data", "tls", "lan.key");
const certPath = path.join(rootDir, "data", "tls", "lan.crt");

if (!fs.existsSync(keyPath) || !fs.existsSync(certPath)) {
  console.error("[lan_https_proxy] Missing TLS cert/key in data/tls/. Run scripts/generate_lan_cert.py first.");
  process.exit(1);
}

const tlsOptions = {
  key: fs.readFileSync(keyPath),
  cert: fs.readFileSync(certPath),
};

function selectUpstream(reqUrl = "") {
  if (reqUrl.startsWith("/api/") || reqUrl.startsWith("/media/") || reqUrl.startsWith("/ws/")) {
    return { host: backendHost, port: backendPort };
  }
  return { host: frontendHost, port: frontendPort };
}

const server = https.createServer(tlsOptions, (req, res) => {
  const upstream = selectUpstream(req.url || "/");
  const headers = {
    ...req.headers,
    "x-forwarded-proto": "https",
    "x-forwarded-host": req.headers.host || "",
  };

  const proxyReq = http.request(
    {
      hostname: upstream.host,
      port: upstream.port,
      path: req.url,
      method: req.method,
      headers,
    },
    (proxyRes) => {
      res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
      proxyRes.pipe(res, { end: true });
    }
  );

  proxyReq.on("error", (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { "Content-Type": "text/plain; charset=utf-8" });
    }
    res.end(`Upstream proxy error: ${err.message}`);
  });

  req.pipe(proxyReq, { end: true });
});

server.on("upgrade", (req, clientSocket, head) => {
  const upstream = selectUpstream(req.url || "/");
  const upstreamSocket = net.connect(upstream.port, upstream.host, () => {
    let rawHeaders = `${req.method} ${req.url} HTTP/${req.httpVersion}\r\n`;
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      rawHeaders += `${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}\r\n`;
    }
    rawHeaders += "\r\n";
    upstreamSocket.write(rawHeaders);
    if (head && head.length > 0) {
      upstreamSocket.write(head);
    }
    clientSocket.pipe(upstreamSocket);
    upstreamSocket.pipe(clientSocket);
  });

  const closeBoth = () => {
    clientSocket.destroy();
    upstreamSocket.destroy();
  };

  clientSocket.on("error", closeBoth);
  upstreamSocket.on("error", closeBoth);
});

server.listen(httpsPort, "0.0.0.0", () => {
  console.log(`SaiYai LAN HTTPS/WSS Gateway listening on https://0.0.0.0:${httpsPort}`);
});
