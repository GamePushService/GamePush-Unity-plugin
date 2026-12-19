// After importing GamePush into a clean project without com.unity.pipeline,
// copy this file into Assets/Editor and run unity run <project> -- -executeMethod ProtoCheck.Run
using System;
using System.IO;
using System.Linq;
using Centrifugal.Centrifuge.Protocol;
using Google.Protobuf;

public static class ProtoCheck
{
    private sealed class ChunkedStream : MemoryStream
    {
        public int ChunkSize;

        public override int Read(byte[] buffer, int offset, int count) =>
            base.Read(buffer, offset, Math.Min(ChunkSize, count));
    }

    public static void Run()
    {
        var assembly = typeof(IMessage).Assembly;
        if (assembly.GetReferencedAssemblies().Any(a => a.Name == "System.Runtime.CompilerServices.Unsafe"))
            throw new Exception("Google.Protobuf still references Unsafe");

        foreach (var channel in new[] { "", "a", new string('A', 128), "Привет 🌐", new string('я', 5000) })
        {
            var command = new Command
            {
                Id = 42,
                Publish = new PublishRequest { Channel = channel, Data = ByteString.CopyFromUtf8("test") }
            };
            if (!command.Equals(Command.Parser.ParseFrom(command.ToByteArray())))
                throw new Exception("Centrifuge publish round trip failed");
        }

        // Exercise both contiguous and split reads/writes against known little-endian bytes.
        byte[] expected = { 0, 0, 192, 63, 0, 0, 0, 0, 0, 0, 2, 192 };
        foreach (int size in new[] { 1, 3, 4, 7, 12, 4096 })
        {
            using var stream = new ChunkedStream { ChunkSize = size };
            var output = new CodedOutputStream(stream, size);
            output.WriteFloat(1.5f);
            output.WriteDouble(-2.25);
            output.Flush();
            if (!expected.SequenceEqual(stream.ToArray()))
                throw new Exception($"Unexpected wire encoding with buffer size {size}");
            stream.Position = 0;
            var input = new CodedInputStream(stream);
            if (input.ReadFloat() != 1.5f || input.ReadDouble() != -2.25)
                throw new Exception($"Unexpected wire decoding with chunk size {size}");
        }
        UnityEngine.Debug.Log("PROTO PASS " + assembly.FullName);
    }
}
