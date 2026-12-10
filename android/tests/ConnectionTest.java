import local.deskpanel.app.Connection;

public final class ConnectionTest {
    private static int cases=0;
    public static void main(String[] args) {
        String key="abcdefghijklmnopqrst_uv-123456";
        String good="http://192.168.1.2:8765/#key="+key;
        check(Connection.parse(good,true).origin.equals("http://192.168.1.2:8765"));
        check(Connection.parse(good,true).url.equals(good));
        check(Connection.parse("10.0.1.20:8765/#key="+key,true).hasKey);
        check(Connection.parse("http://172.31.0.2/",false).origin.equals("http://172.31.0.2:80"));
        String[] invalid={"http://example.com/#key="+key,"http://8.8.8.8/#key="+key,
            "http://127.0.0.1/#key="+key,"http://169.254.1.2/#key="+key,"http://172.32.0.1/#key="+key,
            "http://user:pass@192.168.1.2/#key="+key,"file:///etc/passwd","javascript:alert(1)",
            "https://192.168.1.2/#key="+key,"http://192.168.1.2:65536/#key="+key,
            "http://192.168.1.2:0/#key="+key,"http://192.168.1.2/other#key="+key,
            "http://192.168.1.2/?url=x#key="+key,"http://192.168.1.2/#key=short",
            "http://192.168.1.2/#key="+key+"&evil=true","http://192.168.1.999/#key="+key,
            "http://192.168.001.2/#key="+key,"http://192.168.1.2/#key=%61bcdefghijklmnopqrst",
            "http://192.168.1.2/"};
        for(String url:invalid) {
            try {Connection.parse(url,true);throw new AssertionError("Accepted invalid connection");}
            catch(IllegalArgumentException expected) {cases++;}
        }
        System.out.println("Connection parser: "+cases+" checks passed.");
    }
    private static void check(boolean value) {if(!value)throw new AssertionError();cases++;}
}
