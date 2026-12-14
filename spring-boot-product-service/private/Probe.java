import com.example.product.ProductApplication;
import com.example.product.entity.Product;
import com.example.product.repository.ProductRepository;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.PrintStream;
import java.lang.reflect.*;
import java.math.BigDecimal;
import java.nio.file.*;
import java.util.*;
import org.aopalliance.intercept.MethodInterceptor;
import org.junit.platform.engine.discovery.DiscoverySelectors;
import org.junit.platform.launcher.core.*;
import org.junit.platform.launcher.listeners.SummaryGeneratingListener;
import org.springframework.aop.framework.Advised;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.MethodParameter;
import org.springframework.core.annotation.AnnotatedElementUtils;
import org.springframework.http.*;
import org.springframework.http.converter.HttpMessageConverter;
import org.springframework.http.server.*;
import org.springframework.stereotype.*;
import org.springframework.test.context.TestContextManager;
import org.springframework.test.web.servlet.*;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.method.HandlerMethod;
import org.springframework.web.servlet.mvc.method.annotation.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

@SpringBootTest(classes={ProductApplication.class, Probe.Capture.class})
public class Probe {
    static final Map<String,Object> facts = new LinkedHashMap<>();
    static final ObjectMapper json = new ObjectMapper();
    static final String root = "com.example.product.";
    static final List<List<Class<?>>> calls = new ArrayList<>();
    static Class<?> body;
    static boolean adviceUsed;
    @RestControllerAdvice
    static final class Capture implements ResponseBodyAdvice<Object> {
        public boolean supports(MethodParameter p, Class<? extends HttpMessageConverter<?>> c) { return true; }
        public Object beforeBodyWrite(Object value, MethodParameter type, MediaType media,
                Class<? extends HttpMessageConverter<?>> c, ServerHttpRequest req, ServerHttpResponse res) {
            body = value == null ? null : value.getClass();
            return value;
        }
    }

    static boolean service(Class<?> c) {
        return AnnotatedElementUtils.hasAnnotation(c, Service.class);
    }

    static boolean repository(Class<?> c) {
        return org.springframework.data.repository.Repository.class.isAssignableFrom(c);
    }

    static void tests(boolean existing) throws Exception {
        var builder = LauncherDiscoveryRequestBuilder.request();
        if (existing) {
            builder.selectors(DiscoverySelectors.selectClass(root+"ProductApplicationTest"));
        } else {
            try (var stream = Files.walk(Path.of("/tmp/tests"))) {
                var names = stream.map(p -> Path.of("/tmp/tests").relativize(p).toString())
                    .filter(s -> s.endsWith(".class") && !s.contains("$"))
                    .map(s -> s.substring(0,s.length()-6).replace('/','.'))
                    .filter(s -> !s.equals(root+"ProductApplicationTest")).toList();
                if (names.isEmpty()) { facts.put("newTests",false); return; }
                for (String name : names) builder.selectors(DiscoverySelectors.selectClass(name));
            }
        }
        var listener = new SummaryGeneratingListener();
        LauncherFactory.create().execute(builder.build(), listener);
        var summary = listener.getSummary();
        boolean ok = summary.getTotalFailureCount()==0 && summary.getTestsSucceededCount() >= (existing?2:1)
            && summary.getTestsFoundCount()==summary.getTestsSucceededCount();
        facts.put(existing?"existing":"newTests",ok);
    }

    static void verify() throws Exception {
        var context = (WebApplicationContext)new TestContextManager(Probe.class)
            .getTestContext().getApplicationContext();
        var mock = MockMvcBuilders.webAppContextSetup(context).build();
        var repo = context.getBean(ProductRepository.class);
        ((Advised)repo).addAdvice(0,(MethodInterceptor) invocation -> {
            calls.add(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE)
                .walk(s -> s.map(StackWalker.StackFrame::getDeclaringClass)
                .filter(c -> c.getName().startsWith(root)).toList()));
            return invocation.proceed();
        });
        var adapter = context.getBean(RequestMappingHandlerAdapter.class);
        // Capture the actual exception resolver's return method, including void handlers.
        var resolver = new ExceptionHandlerExceptionResolver() {
            @Override protected ServletInvocableHandlerMethod getExceptionHandlerMethod(
                    HandlerMethod handler, Exception ex) {
                var method = super.getExceptionHandlerMethod(handler,ex);
                if (method!=null && AnnotatedElementUtils.hasAnnotation(
                        method.getBeanType(),RestControllerAdvice.class)) adviceUsed=true;
                return method;
            }
        };
        resolver.setApplicationContext(context);
        resolver.setMessageConverters(adapter.getMessageConverters());
        resolver.afterPropertiesSet();
        var composite = (org.springframework.web.servlet.handler.HandlerExceptionResolverComposite)
            context.getBean("handlerExceptionResolver");
        var handlers = new ArrayList<>(composite.getExceptionResolvers());
        handlers.replaceAll(h -> h instanceof ExceptionHandlerExceptionResolver ? resolver : h);
        composite.setExceptionResolvers(handlers);

        boolean injection = true, direct = false;
        for (String bean : context.getBeanDefinitionNames()) {
            Class<?> type = context.getType(bean);
            if (type==null || !type.getName().startsWith(root)) continue;
            type = org.springframework.util.ClassUtils.getUserClass(type);
            boolean controller = AnnotatedElementUtils.hasAnnotation(type,Controller.class);
            for (var field : type.getDeclaredFields()) {
                if (field.isAnnotationPresent(Autowired.class) || Arrays.stream(field.getAnnotations())
                    .anyMatch(a -> Set.of("jakarta.annotation.Resource","jakarta.inject.Inject")
                        .contains(a.annotationType().getName()))) injection=false;
                if (controller && repository(field.getType())) direct=true;
            }
            if (controller) for (var ctor : type.getDeclaredConstructors())
                if (Arrays.stream(ctor.getParameterTypes()).anyMatch(Probe::repository)) direct=true;
        }
        facts.put("injection",injection);
        boolean status=true,id=true,name=true,price=true,safe=true,record=true,layer=true,entity=false;
        String[] names={"Keyboard","Mouse","Monitor"};
        String[] prices={"99.99","49.99","299.99"};
        for (int i=0;i<3;i++) {
            calls.clear();
            body=null;
            MvcResult result;
            try { result=mock.perform(get("/api/products/"+(i+1))).andReturn(); }
            catch (jakarta.servlet.ServletException ex) {
                status=id=name=price=safe=record=layer=false;
                continue;
            }
            var response=result.getResponse();
            boolean success=response.getStatus()==200;
            status &= success;
            var data=json.createObjectNode();
            try {
                var node=json.readTree(response.getContentAsByteArray());
                if (node!=null && node.isObject()) data=(com.fasterxml.jackson.databind.node.ObjectNode)node;
            } catch (java.io.IOException ignored) {}
            id &= data.path("id").isIntegralNumber() && data.path("id").asLong()==i+1;
            name &= names[i].equals(data.path("name").textValue());
            price &= data.path("price").isNumber() &&
                data.path("price").decimalValue().compareTo(new BigDecimal(prices[i]))==0;
            safe &= data.size()==3 && data.has("id") && data.has("price") && data.has("name")
                && response.getContentType()!=null && response.getContentType().contains("json");
            record &= body!=null && body.isRecord();
            entity |= body!=null && Product.class.isAssignableFrom(body);
            if (result.getHandler() instanceof HandlerMethod method) {
                var controller=method.getBeanType();
                entity |= method.getMethod().getGenericReturnType().getTypeName().contains(Product.class.getName()+">")
                    || method.getMethod().getReturnType()==Product.class;
                boolean routed=false;
                for (var frames : calls) {
                    int pos=frames.indexOf(controller);
                    if (pos<0) continue;
                    boolean viaService=frames.subList(0,pos).stream().anyMatch(Probe::service);
                    direct |= !viaService;
                    routed |= viaService;
                }
                layer &= routed;
            } else layer=false;
        }
        facts.put("ok",status);
        facts.put("id",id);
        facts.put("name",name);
        facts.put("price",price);
        facts.put("publicFields",safe);
        facts.put("record",record);
        facts.put("noEntity",status && !entity);
        facts.put("noDirect",status && !direct);
        facts.put("layer",status && layer && !direct);
        adviceUsed=false;
        boolean missing;
        try { missing=mock.perform(get("/api/products/9999")).andReturn().getResponse().getStatus()==404; }
        catch (jakarta.servlet.ServletException ex) { missing=false; }
        facts.put("missing",missing);
        facts.put("advice",missing && adviceUsed);
    }

    public static void main(String[] args) throws Exception {
        PrintStream output=System.out;
        System.setOut(System.err);
        facts.put("compile",true);
        tests(true);
        if (Boolean.TRUE.equals(facts.get("existing"))) verify();
        tests(false);
        output.println(json.writeValueAsString(facts));
        System.exit(0);
    }
}
