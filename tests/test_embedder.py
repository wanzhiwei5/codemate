import pytest
from codemate.memory.embedder import DummyEmbedder, OpenAIEmbedder, Embedder

@pytest.mark.asyncio
async def test_dummy_embedder_returns_zeros():
    e = DummyEmbedder()
    v = await e.embed("hello")
    assert len(v) == 128
    assert all(x == 0.0 for x in v)

@pytest.mark.asyncio
async def test_dummy_batch_embed():
    e = DummyEmbedder()
    vs = await e.batch_embed(["a", "b"])
    assert len(vs) == 2
    assert all(len(v) == 128 for v in vs)

@pytest.mark.asyncio
async def test_openai_embedder_cannot_instantiate_abstract():
    with pytest.raises(TypeError):
        Embedder()
