"""Small request bodies must be bounded before buffering them."""


class BodyTooLarge(ValueError):
    pass


async def read_bounded_body(chunks, limit):
    if limit < 1:
        raise ValueError("Invalid body limit")
    data = bytearray()
    async for chunk in chunks:
        if len(chunk) > limit - len(data):
            raise BodyTooLarge
        data.extend(chunk)
    return bytes(data)
