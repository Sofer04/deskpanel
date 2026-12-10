package local.deskpanel.app;

import java.net.URI;
import java.net.URISyntaxException;

/** Parse a LAN-only address without DNS, credentials or arbitrary navigation. */
public final class Connection {
    public final String origin;
    public final String url;
    public final boolean hasKey;

    private Connection(String origin, String url, boolean hasKey) {
        this.origin = origin;
        this.url = url;
        this.hasKey = hasKey;
    }

    public static Connection parse(String input, boolean requireKey) {
        if (input == null || input.trim().length() > 2048) throw invalid();
        String text = input.trim();
        if (!text.contains("://")) text = "http://" + text;
        try {
            URI uri = new URI(text);
            String host = uri.getHost();
            if (!"http".equalsIgnoreCase(uri.getScheme()) || host == null || uri.getRawUserInfo() != null
                || uri.getRawQuery() != null || !(uri.getRawPath().isEmpty() || "/".equals(uri.getRawPath()))) throw invalid();
            String[] pieces = host.split("\\.", -1);
            if (pieces.length != 4) throw invalid();
            int[] octets = new int[4];
            for (int i=0; i<4; i++) {
                if (!pieces[i].matches("0|[1-9][0-9]{0,2}")) throw invalid();
                octets[i] = Integer.parseInt(pieces[i]);
                if (octets[i] > 255) throw invalid();
            }
            boolean local = octets[0] == 10 || (octets[0] == 192 && octets[1] == 168)
                || (octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31);
            if (!local) throw invalid();
            int port = uri.getPort() == -1 ? 80 : uri.getPort();
            if (port < 1 || port > 65535) throw invalid();
            String fragment = uri.getRawFragment();
            boolean hasKey = fragment != null && fragment.matches("key=[A-Za-z0-9_-]{20,128}");
            if (fragment != null && !hasKey) throw invalid();
            if (requireKey && !hasKey) throw new IllegalArgumentException("Нужна полная ссылка из настроек на ПК, включая #key=…");
            String origin = "http://" + host + ":" + port;
            return new Connection(origin, origin + "/" + (hasKey ? "#" + fragment : ""), hasKey);
        } catch (URISyntaxException | NumberFormatException e) {
            throw invalid();
        }
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Вставьте ссылку DeskPanel с локальным IP-адресом ПК, например 192.168.1.2.");
    }
}
