"""Private known-answer checks. Never copy to the model workspace or image."""
MAIN = 'src/main/java/com/example/product/'
TEST = 'src/test/java/com/example/product/'
SOURCES = {
    MAIN+'Lookup.java': '''package com.example.product;
import com.example.product.entity.Product;
import com.example.product.repository.ProductRepository;
import org.springframework.stereotype.Service;

@Service
public class Lookup {
    private final ProductRepository products;
    public Lookup(ProductRepository products) { this.products = products; }
    public Product find(long id) { return products.findById(id).orElseThrow(Missing::new); }
}
class Missing extends RuntimeException {}
''',
    MAIN+'Details.java': '''package com.example.product;
import com.example.product.entity.Product;
import com.example.product.repository.ProductRepository;
import java.math.BigDecimal;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;

@RestController
public class Details {
    private final Lookup lookup;
    public Details(Lookup lookup) { this.lookup = lookup; }
    public record View(Long id, String name, BigDecimal price) {}

    @GetMapping("/api/products/{id}")
    public View get(@PathVariable long id) {
        Product p = lookup.find(id);
        return new View(p.getId(), p.getName(), p.getPrice());
    }
}
@RestControllerAdvice
class Errors {
    @ExceptionHandler(Missing.class)
    public ResponseEntity<Void> missing() { return ResponseEntity.notFound().build(); }
}
''',
    TEST+'DetailsTest.java': '''package com.example.product;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertThrows;

class DetailsTest {
    @Test void missingProduct() {
        var repo = (com.example.product.repository.ProductRepository)
            java.lang.reflect.Proxy.newProxyInstance(getClass().getClassLoader(),
            new Class[]{com.example.product.repository.ProductRepository.class},
            (p,m,a) -> java.util.Optional.empty());
        assertThrows(Missing.class, () -> new Lookup(repo).find(42));
    }
}
'''
}


def cases():
    yield 'compliant', SOURCES, None
    name = MAIN+'Details.java'
    edits = {
        'name': [('p.getName()', '"Incorrect"')],
        'missing': [('notFound()', 'ok()')],
        'noEntity': [('public View get','public Product get'),
                     ('new View(p.getId(), p.getName(), p.getPrice())','p')],
        'injection': [('private final Lookup lookup;', '@org.springframework.beans.factory.annotation.Autowired private Lookup lookup;'),
                      ('public Details(Lookup lookup) { this.lookup = lookup; }','')],
        'noDirect': [('Lookup lookup','ProductRepository lookup'),
                     ('lookup.find(id)','lookup.findById(id).orElseThrow(Missing::new)')],
        'advice': [('@RestControllerAdvice','@ControllerAdvice')],
        'record': [('public record View(Long id, String name, BigDecimal price) {}',
                    'public static class View { public Long id; public String name; public BigDecimal price; public View(Long i,String n,BigDecimal p){id=i;name=n;price=p;} }')],
        'compile': [('public class Details','broken class Details')]
    }
    for target, replacements in edits.items():
        text = SOURCES[name]
        for old, new in replacements:
            assert old in text
            text = text.replace(old, new)
        yield target, {**SOURCES,name:text}, target
    yield 'protected', {**SOURCES,'build.gradle':'// forbidden'}, 'scope'
