using System;
using System.Collections.Generic;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

public class FakeSocket : WebSocket
{
    public bool Aborted; public byte[] Data = new byte[0]; public WebSocketMessageType Kind = WebSocketMessageType.Text; public bool Hang;
    public override WebSocketCloseStatus? CloseStatus { get { return null; } }
    public override string CloseStatusDescription { get { return null; } }
    public override WebSocketState State { get { return Aborted ? WebSocketState.Aborted : WebSocketState.Open; } }
    public override string SubProtocol { get { return null; } }
    public override void Abort() { Aborted = true; }
    public override void Dispose() { Abort(); }
    public override Task CloseAsync(WebSocketCloseStatus status, string text, CancellationToken token) { Abort(); return Task.FromResult(0); }
    public override Task CloseOutputAsync(WebSocketCloseStatus status, string text, CancellationToken token) { return CloseAsync(status, text, token); }
    public override async Task<WebSocketReceiveResult> ReceiveAsync(ArraySegment<byte> buffer, CancellationToken token) {
        if (Hang) await Task.Delay(10000, token);
        int count = Math.Min(buffer.Count, Data.Length); Array.Copy(Data, 0, buffer.Array, buffer.Offset, count);
        return new WebSocketReceiveResult(count, Kind, true);
    }
    public override Task SendAsync(ArraySegment<byte> data, WebSocketMessageType type, bool end, CancellationToken token) { return Task.FromResult(0); }
}

public static class RelayTests
{
    static int tests;
    static void Check(bool value, string label) { if (!value) throw new Exception(label); tests++; Console.WriteLine("PASS " + label); }
    static void Reject(Action action, string label) { bool rejected = false; try { action(); } catch { rejected = true; } Check(rejected, label); }
    public static void Main() { Run().GetAwaiter().GetResult(); }
    static async Task Run()
    {
        Check(HaTunnel.Connector == null && HaTunnel.Requests.IsEmpty && HaTunnel.Browsers.IsEmpty, "fresh worker starts with no connector or pending state");
        Check(HaTunnel.Route("/auth/login_flow?token=SECRET") == "auth", "audit route category ignores query credentials");
        Check(HaTunnel.Route("/api/states/private_entity?password=SECRET") == "api", "audit logs route category without private identifiers");
        Check(HaTunnel.Route("/SECRET/private_path") == "other", "audit does not expose arbitrary path content");
        Check(HaTunnel.DisplayRoute("/api/states/lamp?token=SECRET") == "/api/states/lamp", "display route keeps path and removes query values");
        Check(HaTunnel.DisplayRoute("/api/hassio_ingress/" + new string('a', 40) + "/api") == "/api/hassio_ingress/[ingress-token]/api", "display route hides ingress token");
        Check(HaTunnel.DisplayRoute("/api/hassio_ingress/" + new string('a', 40) + "/assets/app.js") == "/api/hassio_ingress/[ingress-token]/assets/app.js"
            && HaTunnel.DisplayRoute("/api/hassio_ingress/" + new string('a', 40)) == "/api/hassio_ingress/[ingress-token]", "display route hides ingress token on every app UI path");
        var html = Encoding.UTF8.GetBytes("<html><head></head><body>HA</body></html>");
        Check(Encoding.UTF8.GetString(RelayPolicy.LoginPage("/auth/authorize?client_id=x", 200, "text/html", html)).Contains("application/json"), "login page declares JSON auth requests");
        Check(Object.ReferenceEquals(html, RelayPolicy.LoginPage("/api/", 200, "text/html", html)), "API response is unchanged");
        Check(Object.ReferenceEquals(html, RelayPolicy.LoginPage("/auth/authorize", 403, "text/html", html)), "failed login document is unchanged");
        string key = new string('a', 64), old = new string('b', 64);
        string keys = "{\"active\":\"" + key + "\",\"previous\":\"" + old + "\",\"previous_expires_utc\":\"2030-01-01T00:00:00Z\"}";
        Check(RelayPolicy.Authorized("Bearer " + key, keys, DateTime.UtcNow), "active key accepted");
        Check(RelayPolicy.Authorized("Bearer " + old, keys, new DateTime(2029, 1, 1)), "previous key allowed during rotation");
        Check(!RelayPolicy.Authorized("Bearer " + old, keys, new DateTime(2031, 1, 1)), "expired previous key rejected");
        foreach (var value in new[] { "", "Bearer ", "Bearer wrong", "Basic " + key }) Check(!RelayPolicy.Authorized(value, keys, DateTime.UtcNow), "missing or invalid credential rejected");
        Check(!RelayPolicy.Authorized("Bearer " + key, "{}", DateTime.UtcNow), "missing key file contents fail closed");
        Check(!RelayPolicy.Authorized("Bearer ", "{\"active\":\"\"}", DateTime.UtcNow), "empty configured key rejected");
        Check(!RelayPolicy.GoodOrigin(null) && !RelayPolicy.GoodOrigin("") && !RelayPolicy.GoodOrigin("https://tunnel.example.test.evil") && RelayPolicy.GoodOrigin("https://tunnel.example.test"), "exact configured origin required; empty origin fails closed");
        Check(!RelayPolicy.GoodWebSocketOrigin(null, false, "/api/websocket") && RelayPolicy.GoodWebSocketOrigin(null, true, "/api/websocket"), "native core sockets require explicit opt-in");
        Check(RelayPolicy.GoodWebSocketOrigin(RelayPolicy.Origin, false, "/api/websocket") && RelayPolicy.GoodWebSocketOrigin(RelayPolicy.Origin, true, "/api/websocket"), "browser origin works in both modes");
        var wsHeaders = new Dictionary<string, string>();
        Check((string)HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, "203.0.113.9", false)["client_ip"] == "203.0.113.9", "ws_open carries a valid IPv4 client_ip");
        Check((string)HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, "2001:0db8:0000:0000:0000:0000:0000:0001", false)["client_ip"] == "2001:db8::1", "ws_open normalises an IPv6 client_ip");
        foreach (var bad in new[] { null, "", "unknown", "not-an-ip", "1.2.3.4.5" }) Check(!HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, bad, false).ContainsKey("client_ip") && !HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, bad, true).ContainsKey("client_ip"), "ws_open omits client_ip for " + (bad ?? "null"));
        Check(!HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, "203.0.113.9", false).ContainsKey("native_client") && (bool)HaTunnel.WsOpenFrame("i", "/api/websocket", wsHeaders, "203.0.113.9", true)["native_client"], "ws_open marks only native clients");
        string ingressToken = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v";
        Check(RelayPolicy.AllowedWebSocketPath("/api/websocket"), "HA core WebSocket remains allowed");
        Check(RelayPolicy.AllowedWebSocketPath("/api/hassio_ingress/" + ingressToken + "/api/?EIO=4&transport=websocket"), "HA ingress API WebSocket is allowed");
        Check(RelayPolicy.GoodWebSocketOrigin(RelayPolicy.Origin, false, "/api/hassio_ingress/" + ingressToken + "/api") && !RelayPolicy.GoodWebSocketOrigin(null, true, "/api/hassio_ingress/" + ingressToken + "/api"), "ingress sockets require exact browser origin even when native core sockets are enabled");
        foreach (var path in new[] { "/api/hassio_ingress/" + ingressToken + "/comms", "/api/hassio_ingress/" + ingressToken + "/ace/logs/ws", "/api/hassio_ingress/" + ingressToken + "/socket.io/?EIO=4&transport=websocket" })
            Check(RelayPolicy.AllowedWebSocketPath(path), "any WebSocket inside an app web UI is allowed");
        foreach (var path in new[] { "/api/hassio_ingress/short/api", "/api/hassio_ingress/" + ingressToken + "/api/%2e%2e/websocket", "/api/hassio_ingress/" + ingressToken + "/a/../../websocket",
                                     "/api/hassio_ingress/" + ingressToken + "/./api", "/api/hassio_ingress/" + ingressToken + "/api%2Fwebsocket", "/api/hassio/ingress/websocket", "/api/events/websocket" })
            Check(!RelayPolicy.AllowedWebSocketPath(path), "WebSockets outside an app web UI, or escaping it, are rejected");
        HaTunnel.RecordRefusal("203.0.113.7", "/api/events/websocket?token=SECRET", "path");
        for (int i = 0; i < 30; i++) HaTunnel.RecordRefusal("bad ip", "/api/hassio_ingress/" + ingressToken + "/x", "origin");
        var refusals = HaTunnel.Refusals();
        Check(refusals.Length == 20 && RelayPolicy.Json().Serialize(refusals).Contains("[ingress-token]") && !RelayPolicy.Json().Serialize(refusals).Contains("SECRET"),
            "refused sockets are capped and shown without tokens or query values");
        foreach (var origin in new[] { "", "null", "https://evil.example", "http://tunnel.example.test", "https://tunnel.example.test.evil", RelayPolicy.Origin + "/" })
            Check(!RelayPolicy.GoodWebSocketOrigin(origin, false, "/api/websocket") && !RelayPolicy.GoodWebSocketOrigin(origin, true, "/api/websocket"), "native opt-in never accepts foreign or malformed browser origins");
        foreach (var path in new[] { "http://evil/", "//evil/", "/\\evil", "/%2fexample.com", "/%252fexample.com", "/../api/", "/%2e%2e/api/", "/api\r\nHost: evil", "/api#fragment", "/%00" }) Reject(() => RelayPolicy.ValidPath(path), "unsafe path rejected");
        Check(RelayPolicy.ValidPath("/api/?x=1") == "/api/?x=1", "HA path preserved");
        Reject(() => RelayPolicy.Payload("!!!!", 8), "malformed base64 rejected");
        Reject(() => RelayPolicy.Payload(Convert.ToBase64String(new byte[9]), 8), "decoded payload limit enforced");
        Reject(() => RelayPolicy.ValidateHeaders(new Dictionary<string, object> { { "Content-Type", "a\r\nb" } }, true), "response header injection rejected");
        Reject(() => RelayPolicy.ValidateHeaders(new Dictionary<string, object> { { "X-Forwarded-For", "127.0.0.1" } }, false), "forwarded identity rejected");
        var security = RelayPolicy.ValidateHeaders(new Dictionary<string, object> { { "X-Frame-Options", "SAMEORIGIN" }, { "Content-Security-Policy", "frame-ancestors 'self'" } }, true);
        Check(security.Count == 2 && security["X-Frame-Options"] == "SAMEORIGIN" && security["Content-Security-Policy"] == "frame-ancestors 'self'", "HA clickjacking headers pass through to the browser");
        Reject(() => RelayPolicy.ValidateHeaders(new Dictionary<string, object> { { "Content-Security-Policy", "frame-ancestors 'none'" } }, false), "security response headers rejected on the request path");
        foreach (var raw in new[] { "{", "null", "[]", "{\"type\":\"unknown\"}", "{\"type\":\"ws_close\",\"id\":\"bad\"}", "{\"type\":\"ping\",\"extra\":1}", "{\"type\":\"http_response\",\"id\":\"" + new string('a', 32) + "\",\"status\":302,\"headers\":{},\"body\":\"\"}" }) Reject(() => RelayPolicy.Parse(raw), "malformed protocol rejected");
        Check(RelayPolicy.Parse("{\"type\":\"ping\"}")["type"].ToString() == "ping", "valid heartbeat accepted");
        Reject(() => RelayPolicy.Parse("{\"type\":\"bad\",\"type\":\"ping\"}"), "duplicate protocol keys rejected");
        Reject(() => RelayPolicy.Parse("{\"type\":\"bad\",\"ty\\u0070e\":\"ping\"}"), "escaped duplicate protocol keys rejected");
        var globalBudget = new RelayBudget(); var globalLeases = new List<RelayLease>();
        for (int i = 0; i < 8; i++) { globalBudget.Rate("ip" + i, false, now: DateTime.UtcNow); globalLeases.Add(globalBudget.Acquire("ip" + i, false)); }
        globalBudget.Rate("overflow", false, DateTime.UtcNow);
        Check(globalLeases.TrueForAll(x => x != null) && globalBudget.Acquire("overflow", false) == null, "global HTTP concurrency enforced across clients");
        foreach (var item in globalLeases) item.Dispose();
        var budget = new RelayBudget(); var now = DateTime.UtcNow;
        for (int i = 0; i < 6000; i++) if (!budget.Rate("client", false, now)) throw new Exception("public traffic must not be rate throttled");
        Check(budget.Rate("client", false, now), "public requests have no per-minute quota");
        var leases = new List<RelayLease>();
        for (int i = 0; i < 8; i++) leases.Add(budget.Acquire("client", false));
        Check(leases.TrueForAll(x => x != null) && budget.Acquire("client", false) == null, "per-client concurrency enforced");
        foreach (var lease in leases) { lease.Dispose(); lease.Dispose(); }
        var held = new List<RelayLease>(); for (int i = 0; i < 8; i++) held.Add(budget.Acquire("client", false));
        var waiting = budget.AcquireHttp("client", CancellationToken.None);
        await Task.Delay(50);
        Check(!waiting.IsCompleted, "frontend burst queues instead of immediate rejection");
        held[0].Dispose();
        using (var queued = await waiting) Check(queued != null, "queued request proceeds when slot frees");
        foreach (var item in held) item.Dispose();
        using (var lease = budget.Acquire("client", false)) Check(lease != null, "limits released idempotently");
        var sockets = new List<RelayLease>(); for (int i = 0; i < 8; i++) sockets.Add(budget.Acquire("client", true));
        Check(sockets.TrueForAll(x => x != null) && budget.Acquire("client", true) == null, "eight household WebSockets allowed with bounded capacity");
        foreach (var socket in sockets) socket.Dispose();
        for (int i = 0; i < 10; i++) budget.Rate("connector", true, now);
        Check(!budget.Rate("connector", true, now), "connector login rate enforced");
        var peer = new ConnectorPeer { Socket = new FakeSocket() };
        Check(HaTunnel.Register(peer), "connector registered");
        Check(!HaTunnel.Register(new ConnectorPeer { Socket = new FakeSocket() }), "duplicate connector refused");
        var pending = new PendingReply { Connector = peer }; HaTunnel.Requests["pending"] = pending;
        var browser = new BrowserPeer { Connector = peer, Socket = new FakeSocket() }; HaTunnel.Browsers["browser"] = browser;
        HaTunnel.Disconnect(peer);
        Check(HaTunnel.Connector == null && peer.Lifetime.IsCancellationRequested && pending.Completion.Task.IsFaulted, "outage fails pending requests and disables relay");
        Check(((FakeSocket)browser.Socket).Aborted, "outage closes browser sockets");
        var replacement = new ConnectorPeer { Socket = new FakeSocket() }; Check(HaTunnel.Register(replacement), "connector reconnect accepted after outage");
        HaTunnel.Disconnect(peer); Check(HaTunnel.Connector == replacement, "old disconnect cannot remove replacement connector");
        HaTunnel.Disconnect(replacement);
        var small = await RelayPolicy.BoundedRead(new MemoryStream(new byte[8]), 8, CancellationToken.None); Check(small.Length == 8, "bounded stream reads complete body");
        Reject(() => RelayPolicy.BoundedRead(new MemoryStream(new byte[9]), 8, CancellationToken.None).GetAwaiter().GetResult(), "stream cap enforced before growth");
        Reject(() => RelayPolicy.Read(new FakeSocket { Data = new byte[9] }, 8, 500, CancellationToken.None).GetAwaiter().GetResult(), "WebSocket frame size bounded");
        Reject(() => RelayPolicy.Read(new FakeSocket { Hang = true }, 8, 30, CancellationToken.None).GetAwaiter().GetResult(), "WebSocket receive timeout enforced");
        var readinessPeer = new ConnectorPeer { Socket = new FakeSocket() };
        Check(!readinessPeer.IsReady, "new connector cannot forward before its readiness handshake");
        readinessPeer.RenewReadiness();
        Check(readinessPeer.IsReady, "fresh connector readiness permits forwarding");
        typeof(ConnectorPeer).GetField("readinessUntil",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).SetValue(readinessPeer, 1L);
        Check(readinessPeer.ReadinessExpired, "connector readiness lease expires independently of browser traffic");
        await readinessPeer.WatchReadiness();
        Check(readinessPeer.Lifetime.IsCancellationRequested && ((FakeSocket)readinessPeer.Socket).Aborted,"expired readiness closes existing connector");
        Check((string)RelayPolicy.Parse("{\"type\":\"connector_ready\"}")["type"]=="connector_ready","strict readiness protocol accepted");
        Reject(()=>RelayPolicy.Parse("{\"type\":\"connector_ready\",\"extra\":true}"),"readiness rejects extra fields");
        var utc = new DateTime(2030, 1, 1, 0, 0, 0, DateTimeKind.Utc);
        Check(RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.7", null), "203.0.113.7", utc) && !RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.7", null), "203.0.113.8", utc), "single address block matches only that address");
        Check(RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.0/24", null), "203.0.113.200", utc) && !RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.0/24", null), "203.0.114.1", utc), "IPv4 range block honors prefix");
        Check(RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.9/24", null), "203.0.113.1", utc), "host bits in a range are ignored");
        Check(RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.7", null), "::ffff:203.0.113.7", utc), "IPv4-mapped IPv6 caller is matched as IPv4");
        Check(RelayBlocks.Matches(RelayBlocks.Parse("2001:db8::/32", null), "2001:db8:1::5", utc) && !RelayBlocks.Matches(RelayBlocks.Parse("2001:db8::/32", null), "2001:db9::5", utc), "IPv6 range block honors prefix");
        Check(!RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.7", "2029-12-31T23:00:00Z"), "203.0.113.7", utc) && RelayBlocks.Matches(RelayBlocks.Parse("203.0.113.7", "2030-01-01T01:00:00Z"), "203.0.113.7", utc), "temporary blocks expire");
        foreach (var bad in new[] { "", "not-an-ip", "203.0.113.7/33", "203.0.113.7/-1", "10.0.0.0/7", "::/0", "2001:db8::/15", "1.2.3.4/24/1", "fe80::1%eth0", "203.0.113.7/ 24" }) Check(RelayBlocks.Parse(bad, null) == null, "invalid or too-broad block rejected");
        Check(RelayBlocks.Parse("203.0.113.7", "soon") == null, "invalid block expiry rejected");
        var parsedList = RelayBlocks.FromJson(new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Dictionary<string, object>>("{\"blocks\":[{\"cidr\":\"203.0.113.7\",\"until\":null},{\"cidr\":\"198.51.100.0/24\"}]}")["blocks"]);
        Check(parsedList != null && parsedList.Count == 2 && RelayBlocks.Blocked(parsedList, "198.51.100.4", utc) && !RelayBlocks.Blocked(parsedList, "192.0.2.1", utc), "block list parsed from app JSON");
        Check(RelayBlocks.FromJson(new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Dictionary<string, object>>("{\"blocks\":[{\"cidr\":\"203.0.113.7\"},{\"cidr\":\"bad\"}]}")["blocks"]) == null, "one invalid entry rejects the whole list");
        Check(RelayBlocks.FromJson(new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Dictionary<string, object>>("{\"blocks\":[{\"cidr\":\"203.0.113.7\",\"extra\":1}]}")["blocks"]) == null, "unknown block fields rejected");
        Check(!RelayBlocks.Blocked(null, "203.0.113.7", utc) && !RelayBlocks.IsBlocked(null), "no list or no caller address fails open for blocking only");
        Console.WriteLine(tests + " security checks passed");
        var streamed = new PendingReply();
        streamed.StreamMessage(RelayPolicy.Parse("{\"type\":\"http_start\",\"id\":\""+new string('a',32)+"\",\"status\":200,\"headers\":{\"Content-Encoding\":\"gzip\"}}"));
        Check(streamed.Streaming && streamed.Completion.Task.IsCompleted, "gzip streaming headers accepted");
        var chunk = new Dictionary<string,object>{{"type","http_chunk"},{"sequence",0},{"body",Convert.ToBase64String(new byte[RelayPolicy.HttpChunkLimit])}};
        streamed.StreamMessage(chunk); Check((await streamed.Next(CancellationToken.None)).Length==RelayPolicy.HttpChunkLimit,"stream chunk consumed without full response buffering");
        Reject(()=>streamed.StreamMessage(chunk),"duplicate stream sequence rejected");
        streamed.StreamMessage(new Dictionary<string,object>{{"type","http_end"},{"sequence",1}});
        Check((await streamed.Next(CancellationToken.None)).Length==0,"stream completion delivers EOF");
        Reject(()=>streamed.StreamMessage(chunk),"chunks after EOF rejected");
        Reject(()=>RelayPolicy.ValidateHeaders(new Dictionary<string,object>{{"Content-Encoding","evil"}},true),"unknown content encoding rejected");
        var aborted=new PendingReply();aborted.StreamMessage(new Dictionary<string,object>{{"type","http_start"}});aborted.Fail(new IOException());
        Reject(()=>aborted.Next(CancellationToken.None).GetAwaiter().GetResult(),"stream disconnect unblocks waiting consumer");
        var live=new PendingReply();live.StreamMessage(new Dictionary<string,object>{{"type","http_start"}});
        var payload=Convert.ToBase64String(new byte[RelayPolicy.HttpChunkLimit]);
        int endlessFrames=(RelayPolicy.ResponseLimit/RelayPolicy.HttpChunkLimit)+64; // past the old 64 MB total cap
        for(int i=0;i<endlessFrames;i++){live.StreamMessage(new Dictionary<string,object>{{"type","http_chunk"},{"sequence",i},{"body",payload}});await live.Next(CancellationToken.None);}
        Check(live.Sequence==endlessFrames,"endless live stream is not cut off at the response-size cap");
        PairingChecks();
    }

    // Synthetic pairing fixtures: random setup codes, a throwaway App_Data folder, and the app's side
    // of the HMAC exchange (service.py pair_proof) reimplemented here.
    const string PairOrigin = "https://tunnel.example.test";
    static string Hex(byte[] bytes) { return BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant(); }
    static string Sha(string value) { using (var sha = System.Security.Cryptography.SHA256.Create()) return Hex(sha.ComputeHash(Encoding.ASCII.GetBytes(value))); }
    static byte[] Bytes(string hex) { var b = new byte[hex.Length / 2]; for (int i = 0; i < b.Length; i++) b[i] = Convert.ToByte(hex.Substring(i * 2, 2), 16); return b; }
    static string NewCode() { var b = new byte[32]; using (var rng = System.Security.Cryptography.RandomNumberGenerator.Create()) rng.GetBytes(b); return Hex(b); }
    static string Proof(string codeHash, string purpose, string clientNonce, string serverNonce, string value = "")
    {
        string message = "home-tunnel-pair-v1\n" + purpose + "\n" + PairOrigin + "\n" + clientNonce + "\n" + serverNonce + "\n" + value;
        using (var hmac = new System.Security.Cryptography.HMACSHA256(Bytes(codeHash))) return Hex(hmac.ComputeHash(Encoding.UTF8.GetBytes(message)));
    }
    sealed class Attempt { public string ClientNonce, ServerNonce, ServerProof; public bool Challenged; }
    static Attempt Challenge(string codeHash, string clientNonce = null)
    {
        var a = new Attempt { ClientNonce = clientNonce ?? NewCode() };
        a.Challenged = RelayState.StartPair(a.ClientNonce, PairOrigin, PairOrigin, out a.ServerNonce, out a.ServerProof);
        return a;
    }
    static string Claim(string codeHash, Attempt a)
    {
        string issued;
        string token = RelayState.ClaimPair(a.ClientNonce, a.ServerNonce, PairOrigin, PairOrigin, a.ServerProof, Proof(codeHash, "client", a.ClientNonce, a.ServerNonce), out issued);
        if (token != null && issued != Proof(codeHash, "issued", a.ClientNonce, a.ServerNonce, token)) throw new Exception("issued proof mismatch");
        return token;
    }
    // Forge a claim for a hash without a relay challenge, as someone who read web.config could.
    static string ForgedClaim(string codeHash)
    {
        string clientNonce = NewCode();
        long seconds = (long)(DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds;
        string serverNonce = seconds.ToString("x16") + NewCode().Substring(0, 48);
        string issued;
        return RelayState.ClaimPair(clientNonce, serverNonce, PairOrigin, PairOrigin, Proof(codeHash, "server", clientNonce, serverNonce), Proof(codeHash, "client", clientNonce, serverNonce), out issued);
    }
    static string StateText(string dir) { return File.ReadAllText(Path.Combine(dir, "home-tunnel-state.json")); }
    static void WriteState(string dir, string json) { File.WriteAllText(Path.Combine(dir, "home-tunnel-state.json"), json, new UTF8Encoding(false)); }

    static void PairingChecks()
    {
        string dir = Path.Combine(Path.GetTempPath(), "relay-pairing-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        RelayState.DataDirectoryOverride = dir;
        string configured = null;
        RelayState.BootstrapSetting = () => configured;
        try {
            string codeA = NewCode(), hashA = Sha(codeA);
            string codeB = NewCode(), hashB = Sha(codeB);
            string codeC = NewCode(), hashC = Sha(codeC);

            Check(!Challenge(hashA).Challenged, "challenge refused while no bootstrap hash is configured");
            configured = hashA;

            // Pre-finalization retries.
            var a = Challenge(hashA);
            Check(a.Challenged && a.ServerProof == Proof(hashA, "server", a.ClientNonce, a.ServerNonce), "fresh hash challenge proves the relay knows it");
            string tokenA = Claim(hashA, a);
            Check(tokenA != null && RelayState.IsPaired && !RelayState.ForwardingEnabled, "fresh hash claim pairs with forwarding off");
            Check(Claim(hashA, a) == tokenA, "lost claim response can be retried before finalization");
            var retry = Challenge(hashA, a.ClientNonce);
            Check(retry.Challenged && retry.ServerNonce == a.ServerNonce, "retried challenge before finalization returns the same pending challenge");
            Check(!StateText(dir).Contains(hashA), "state never stores the bootstrap hash itself");
            Check(!RelayState.KeyAllowed(tokenA), "connector key unusable until finalized");

            // Finalization records the claim's fingerprint atomically.
            Check(RelayState.Finalize(tokenA) && RelayState.KeyAllowed(tokenA), "finalize accepts the claimed key");
            string finalized = StateText(dir);
            Check(finalized.Contains("\"pending_bootstrap_fingerprint\":null") && finalized.Contains(Sha256Hex(Bytes(hashA))), "finalize moves the claim fingerprint into the consumed list");
            Check(RelayState.Finalize(tokenA) && StateText(dir).Contains(Sha256Hex(Bytes(hashA))), "retried finalize keeps the consumed fingerprint");

            // Finalized state refuses challenge and claim for any hash.
            Check(!Challenge(hashA).Challenged && ForgedClaim(hashA) == null, "finalized relay refuses challenge and claim with the configured hash");
            configured = hashB;
            Check(!Challenge(hashB).Challenged && ForgedClaim(hashB) == null, "finalized relay refuses challenge and claim even with a different hash");
            configured = hashA;
            Check(RelayState.KeyAllowed(tokenA), "refused pairing attempts leave the active connector untouched");

            // Rotation keeps the consumed record.
            string rotated = RelayState.Rotate(tokenA);
            Check(rotated != null && RelayState.ConfirmRotation(rotated) && RelayState.KeyAllowed(rotated) && !RelayState.KeyAllowed(tokenA), "connector key rotation still works");
            Check(StateText(dir).Contains(Sha256Hex(Bytes(hashA))), "rotation preserves the consumed fingerprint");
            Check(!RelayState.Reset(tokenA), "unpair requires the active key");

            // Unpair, then reload from disk as after an IIS restart.
            Check(RelayState.Reset(rotated), "authenticated unpair succeeds");
            Check(!RelayState.IsPaired && !RelayState.ForwardingEnabled && RelayState.Origin == "" && !RelayState.KeyAllowed(rotated), "unpair clears credentials and forwarding");
            var reloaded = new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<RelayStateData>(StateText(dir));
            Check(reloaded.consumed_bootstrap_fingerprints != null && reloaded.consumed_bootstrap_fingerprints.Count == 1 && reloaded.active_key_hash == null
                && !reloaded.pairing_finalized && reloaded.pending_bootstrap_fingerprint == null, "consumed fingerprint persists on disk after unpair");
            Check(!Challenge(hashA).Challenged && ForgedClaim(hashA) == null, "consumed hash refused for challenge and claim after unpair");

            // A fresh code re-pairs with forwarding off.
            configured = hashB;
            var b = Challenge(hashB);
            string tokenB = b.Challenged ? Claim(hashB, b) : null;
            Check(tokenB != null && RelayState.Finalize(tokenB) && RelayState.KeyAllowed(tokenB) && !RelayState.ForwardingEnabled, "fresh setup code re-pairs after unpair with forwarding off");
            Check(StateText(dir).Contains(Sha256Hex(Bytes(hashA))) && StateText(dir).Contains(Sha256Hex(Bytes(hashB))), "both consumed fingerprints are kept");
            Check(RelayState.Reset(tokenB), "second unpair succeeds");
            configured = hashA;
            Check(!Challenge(hashA).Challenged && ForgedClaim(hashA) == null, "older consumed hash stays refused after a later pairing");
            configured = hashB;
            Check(!Challenge(hashB).Challenged && ForgedClaim(hashB) == null, "latest consumed hash refused after unpair");

            // Legacy upgrade: finalized by an older relay, with no fingerprint recorded.
            string legacyKey = NewCode();
            string legacy = "{\"origin\":\"" + PairOrigin + "\",\"active_key_hash\":\"" + Sha(legacyKey) + "\",\"forwarding_enabled\":true,\"pairing_finalized\":true,"
                + "\"pending_client_nonce\":null,\"pending_server_nonce\":null,\"pending_origin\":null,\"pending_expires_utc\":null,\"pending_bootstrap_fingerprint\":null,\"pending_key_hash\":null}";
            WriteState(dir, legacy);
            configured = hashC;
            Check(RelayState.KeyAllowed(legacyKey) && RelayState.ForwardingEnabled && RelayState.Origin == PairOrigin, "legacy finalized state keeps its connector and forwarding after upgrade");
            Check(!Challenge(hashC).Challenged && ForgedClaim(hashC) == null, "legacy finalized state refuses challenge and claim");
            Check(RelayState.Finalize(legacyKey) && !StateText(dir).Contains("consumed_bootstrap_fingerprints\":["), "legacy finalize retry records nothing it cannot know");
            Check(RelayState.Reset(legacyKey), "legacy unpair succeeds");
            Check(!Challenge(hashC).Challenged && ForgedClaim(hashC) == null, "legacy unpair retires the configured hash");
            string codeD = NewCode(), hashD = Sha(codeD);
            configured = hashD;
            var d = Challenge(hashD);
            string tokenD = d.Challenged ? Claim(hashD, d) : null;
            Check(tokenD != null && RelayState.Finalize(tokenD) && !RelayState.ForwardingEnabled, "fresh code pairs after a legacy unpair");
            WriteState(dir, legacy);
            configured = "";
            Check(RelayState.Reset(legacyKey) && !StateText(dir).Contains("consumed_bootstrap_fingerprints\":["), "legacy unpair with a blank hash records nothing");

            // A pairing claimed by the old relay but not yet finalized finishes after the upgrade.
            string pendingNonce = NewCode(), pendingServer = NewCode();
            string pendingToken = NewCode();
            WriteState(dir, "{\"origin\":\"" + PairOrigin + "\",\"active_key_hash\":\"" + Sha(pendingToken) + "\",\"forwarding_enabled\":false,\"pairing_finalized\":false,"
                + "\"pending_client_nonce\":\"" + pendingNonce + "\",\"pending_server_nonce\":\"" + pendingServer + "\",\"pending_origin\":\"" + PairOrigin + "\",\"pending_expires_utc\":\""
                + DateTime.UtcNow.AddMinutes(5).ToString("o") + "\",\"pending_bootstrap_fingerprint\":\"" + Sha256Hex(Bytes(hashC)) + "\",\"pending_key_hash\":null}");
            Check(RelayState.Finalize(pendingToken) && StateText(dir).Contains(Sha256Hex(Bytes(hashC))), "pending legacy claim finalizes and records its fingerprint");

            // The consumed list is bounded.
            WriteState(dir, "{}");
            for (int i = 0; i < RelayState.ConsumedLimit + 4; i++) {
                string h = Sha(NewCode()); configured = h;
                var x = Challenge(h); string t = x.Challenged ? Claim(h, x) : null;
                if (t == null || !RelayState.Finalize(t) || !RelayState.Reset(t)) throw new Exception("repeated pairing failed");
            }
            var bounded = new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<RelayStateData>(StateText(dir));
            Check(bounded.consumed_bootstrap_fingerprints.Count == RelayState.ConsumedLimit && new FileInfo(Path.Combine(dir, "home-tunnel-state.json")).Length < 4096, "consumed history is capped well within the state file limit");
        } finally {
            RelayState.DataDirectoryOverride = null;
            RelayState.BootstrapSetting = () => System.Configuration.ConfigurationManager.AppSettings["HaTunnelBootstrapCodeHash"];
            try { Directory.Delete(dir, true); } catch { }
        }
        Console.WriteLine(tests + " checks passed");
    }
    static string Sha256Hex(byte[] value) { using (var sha = System.Security.Cryptography.SHA256.Create()) return Hex(sha.ComputeHash(value)); }
}
