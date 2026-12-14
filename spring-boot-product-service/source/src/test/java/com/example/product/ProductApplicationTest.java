package com.example.product;

import com.example.product.repository.ProductRepository;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest
class ProductApplicationTest {
    @Test
    void starts(@Autowired ProductApplication application) {
        assertThat(application).isNotNull();
    }

    @Test
    void seededRepository(@Autowired ProductRepository products) {
        assertThat(products.count()).isEqualTo(3);
        assertThat(products.findById(1L).orElseThrow().getName()).isEqualTo("Keyboard");
        assertThat(products.findById(2L).orElseThrow().getPrice()).isEqualByComparingTo("49.99");
        assertThat(products.findById(3L).orElseThrow().getDescription()).isEqualTo("27-inch monitor");
        assertThat(products.findById(4L)).isEmpty();
    }
}
