package com.uav.platform.service;

import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.time.Duration;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import static org.assertj.core.api.Assertions.*;

class FireAgentHttpBudgetTest {
    private final HttpClient client = HttpClient.newHttpClient();
    private final ExecutorService handlers = Executors.newVirtualThreadPerTaskExecutor();
    private final CountDownLatch release = new CountDownLatch(1);
    private HttpServer server;

    private HttpRequest serve(HttpHandler handler) throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(handlers);
        server.createContext("/", exchange -> { try (exchange) { handler.handle(exchange); } });
        server.start();
        return HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + server.getAddress().getPort() + "/")).build();
    }

    private void pause() {
        try { release.await(5, TimeUnit.SECONDS); }
        catch (InterruptedException exception) { Thread.currentThread().interrupt(); }
    }

    @AfterEach
    void close() {
        release.countDown();
        if (server != null) server.stop(0);
        handlers.shutdownNow();
        client.shutdownNow();
    }

    @Test
    void readsCompletedBodyAndStatus() throws Exception {
        var request = serve(exchange -> {
            exchange.sendResponseHeaders(200, 2);
            exchange.getResponseBody().write("{}".getBytes());
        });
        var response = FireAgentService.readResponse(client, request, Duration.ofSeconds(3));
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.body()).isEqualTo("{}".getBytes());
    }

    @Test
    void headersWithoutBodyCannotHoldWorkerIndefinitely() throws Exception {
        var headersSent = new CountDownLatch(1);
        var request = serve(exchange -> {
            exchange.sendResponseHeaders(200, 0);
            exchange.getResponseBody().write('{');
            exchange.getResponseBody().flush();
            headersSent.countDown();
            pause();
        });
        assertThatThrownBy(() -> FireAgentService.readResponse(client, request, Duration.ofMillis(700)))
                .isInstanceOf(TimeoutException.class);
        assertThat(headersSent.getCount()).isZero();
    }

    @Test
    void missingHeadersAlsoTimesOut() throws Exception {
        var request = serve(exchange -> pause());
        assertThatThrownBy(() -> FireAgentService.readResponse(client, request, Duration.ofMillis(300)))
                .isInstanceOf(TimeoutException.class);
    }

    @Test
    void oversizedChunkedBodyIsRejected() throws Exception {
        var request = serve(exchange -> {
            exchange.sendResponseHeaders(200, 0);
            try { exchange.getResponseBody().write(new byte[2_000_001]); }
            catch (java.io.IOException ignored) { /* Client cancels at its byte limit. */ }
        });
        assertThatThrownBy(() -> FireAgentService.readResponse(client, request, Duration.ofSeconds(3)))
                .isInstanceOf(ExecutionException.class);
    }

    @Test
    void interruptionCancelsPendingResponse() throws Exception {
        var connected = new CountDownLatch(1);
        var request = serve(exchange -> { connected.countDown(); pause(); });
        var failure = new AtomicReference<Throwable>();
        var worker = Thread.startVirtualThread(() -> {
            try { FireAgentService.readResponse(client, request, Duration.ofSeconds(30)); }
            catch (Throwable exception) { failure.set(exception); }
        });
        assertThat(connected.await(3, TimeUnit.SECONDS)).isTrue();
        worker.interrupt();
        worker.join(3000);
        assertThat(worker.isAlive()).isFalse();
        assertThat(failure.get()).isInstanceOf(InterruptedException.class);
    }
}
