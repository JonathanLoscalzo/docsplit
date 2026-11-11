-- The product API ships `web_default` (products/api/pipelines); `ocr_llm` only exists in the core examples.
update settings set value = '"web_default"' where key = 'default_pipeline' and value = '"ocr_llm"';
