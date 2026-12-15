package zwriter.previewfixtures;

import java.util.Arrays;
import java.util.List;

import org.zkoss.bind.annotation.Command;

/**
 * ViewModel for {@code preview-fixtures/listeners-mvvm.zul}, the {@code --listeners} fixture.
 * It has {@code save} and {@code pick}; the page also calls {@code sav}, which must be reported
 * as a command with no handler.
 */
public class ListenersViewModel {

    public List<String> getItems() {
        return Arrays.asList("a", "b");
    }

    @Command
    public void save() {
    }

    @Command
    public void pick() {
    }
}
