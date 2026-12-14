package com.example.product;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest
class CatalogTest {
    @Test void activeListings(@Autowired org.springframework.web.context.WebApplicationContext context) throws Exception {
        var mvc = org.springframework.test.web.servlet.setup.MockMvcBuilders.webAppContextSetup(context).build();
        var result = mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get("/api/catalog"))
            .andReturn().getResponse();
        assertThat(result.getStatus()).isEqualTo(200);
        var json = new com.fasterxml.jackson.databind.ObjectMapper();
        assertThat(json.readTree(result.getContentAsByteArray())).isEqualTo(json.readTree("""
            [{"id":1,"title":"Pen","supplier":"Acme"},{"id":2,"title":"Book","supplier":"North"}]
            """));
    }
}
